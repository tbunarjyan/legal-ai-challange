"""The learn flow: N documents in, one stored draft template out.

Stages, each recorded: INGEST, PARSE, ANNOTATE, PATTERN_DETECT, SYNTHESIZE,
BUILD_TEMPLATE, TEMPLATE_QA, AWAITING_REVIEW.

Degradation is decided per stage. A failed annotator drops one document from
consensus, because N-1 documents still learn a template. A failed synthesiser
aborts the run, because there is nothing to name the template with.

TEMPLATE_QA may overrule the synthesizer when evidence disagrees; those
resolutions are recorded as ConflictEvent rows on the result.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from lps import agents
from lps.config import Config
from lps.induction import VARIANT_SIMILARITY, induce
from lps.provider import Cache
from lps.pipeline.runtime import AGENT_FAILURES, MAX_WORKERS, PipelineError, agent_context
from lps.conflicts import CORPUS, SYNTHESIZER, resolve
from lps.schemas import ConflictEvent, DocAnnotation, ParsedDoc, SourceAnomaly, Template
from lps.settings import setting
from lps.storage import Store
from lps.templating import QAReport, annotator_locks, build_template, run_template_qa

MIN_DOCS_TO_LEARN: int = int(setting("pipeline.min_docs_to_learn"))


@dataclass
class LearnResult:
    run_id: str
    template: Template
    qa: QAReport
    annotations: dict[str, DocAnnotation]
    dropped_docs: list[str] = field(default_factory=list)
    conflicts: list[ConflictEvent] = field(default_factory=list)
    source_anomalies: list[SourceAnomaly] = field(default_factory=list)
    calls_used: int = 0


def learn(
    docs: list[ParsedDoc],
    *,
    config: Config,
    store: Store,
    cache: Cache | None = None,
    run_id: str | None = None,
    variant_threshold: float = VARIANT_SIMILARITY,
) -> LearnResult:
    """`variant_threshold` is here for `lps calibrate` to sweep; leave it alone."""
    if not docs:
        raise PipelineError("No documents to learn from.")

    doc_type = docs[0].doc_type
    run_id = run_id or f"learn-{doc_type}-{uuid.uuid4().hex[:8]}"
    limit = int(config.budget.get("learn_base_calls", 4)) + len(docs)
    ctx = agent_context(config, store, cache, run_id, limit)
    runs = store.runs

    runs.create(run_id, "learn", doc_type)
    runs.record_stage(run_id, 0, "INGEST", "done", f"{len(docs)} document(s): {', '.join(d.doc_id for d in docs)}")
    runs.record_stage(run_id, 1, "PARSE", "done", f"{sum(len(d.sections) for d in docs)} sections parsed")

    annotations, dropped = _annotate_all(ctx, docs, store, run_id)
    anomalies = _source_anomalies(annotations)
    kept = [doc for doc in docs if doc.doc_id not in dropped]
    if len(kept) < MIN_DOCS_TO_LEARN:
        runs.record_stage(run_id, 2, "ANNOTATE", "failed", f"only {len(kept)} usable document(s)")
        runs.finish(run_id, "failed", ctx.budget.used, "Too few usable documents to learn a shared pattern.")
        raise PipelineError(
            f"Need at least {MIN_DOCS_TO_LEARN} usable documents; {len(kept)} survived annotation."
        )

    induction = induce(kept, annotations, variant_threshold=variant_threshold)
    runs.record_stage(
        run_id, 3, "PATTERN_DETECT", "done",
        f"{len(induction.clusters)} section cluster(s), {len(induction.variables)} variable candidate(s) "
        f"(deterministic; no model)",
    )

    try:
        synthesis = agents.synthesize(ctx, induction)
    except AGENT_FAILURES as error:
        runs.record_stage(run_id, 4, "SYNTHESIZE", "failed", str(error))
        runs.finish(run_id, "failed", ctx.budget.used, "Synthesiser failed; no template produced.")
        raise PipelineError(f"Synthesiser failed, so there is no template to build: {error}") from error

    runs.record_stage(run_id, 4, "SYNTHESIZE", "done", f"{len(synthesis.variable_names)} variable(s) named")

    version = store.templates.next_version(doc_type)
    template = build_template(
        induction,
        synthesis,
        template_id=f"{doc_type}-v{version}",
        version=version,
        parent_version=version - 1 if version > 1 else None,
    )
    lock_overrides = annotator_locks(template, synthesis, induction.protected_lines)
    build_detail = (
        f"{sum(len(section.content) for section in template.sections)} element(s) "
        f"assembled from induction + synthesis"
    )
    if lock_overrides:
        build_detail += f"; {len(lock_overrides)} span(s) locked on the annotator's reading"
    runs.record_stage(run_id, 5, "BUILD_TEMPLATE", "done", build_detail)

    qa = run_template_qa(template, kept)
    qa.conflicts.extend(_lock_conflicts(lock_overrides))
    corrections = qa.corrections()
    if qa.conflicts:
        detail = (
            f"{len(qa.conflicts)} override(s) of synthesizer by evidence: "
            + "; ".join(f"{c.subject}" for c in qa.conflicts[:5])
            + (f" (+{len(qa.conflicts) - 5} more)" if len(qa.conflicts) > 5 else "")
            + f"; mean coverage {qa.mean_coverage:.0%}"
        )
        status = "degraded"
    else:
        detail = (
            f"{len(corrections)} correction(s), {len(qa.warnings())} warning(s), "
            f"mean coverage {qa.mean_coverage:.0%}"
        )
        status = "done"
    runs.record_stage(run_id, 6, "TEMPLATE_QA", status, detail)
    runs.record_conflicts(run_id, qa.conflicts)

    store.templates.save(template)
    runs.record_stage(run_id, 7, "AWAITING_REVIEW", "done", "Template saved as draft; a human must approve it.")
    runs.finish(
        run_id, "succeeded", ctx.budget.used,
        f"Template {template.template_id} learned from {len(kept)} document(s).",
    )

    return LearnResult(
        run_id=run_id,
        template=template,
        qa=qa,
        annotations=annotations,
        dropped_docs=dropped,
        conflicts=list(qa.conflicts),
        source_anomalies=anomalies,
        calls_used=ctx.budget.used,
    )


def _lock_conflicts(overrides: list[tuple[str, str]]) -> list[ConflictEvent]:
    """Two agents read the same clause differently and the corpus settled it.

    The annotator, reading the filings, copied the line out as one that must not be
    reworded; the synthesiser, reading the induction, did not propose locking it.
    Neither outranks the other, so the lock stands only because every filing carries
    the line or it reads as legal language - which makes this the corpus overruling
    the synthesiser, and it is recorded as such.
    """
    return [
        resolve(
            stage="BUILD_TEMPLATE",
            winner=CORPUS,
            loser=SYNTHESIZER,
            subject=element_id,
            reason=f"Annotator flagged this line as not to be reworded: {text[:80]!r}. Locked.",
        )
        for element_id, text in overrides
    ]


def _source_anomalies(annotations: dict[str, DocAnnotation]) -> list[SourceAnomaly]:
    """What the annotator found odd in the filings themselves.

    Not defects in the template: defects in the corpus it was learned from, which
    is a different question and one a lawyer, not the system, has to answer.
    """
    return [
        SourceAnomaly(doc_id=annotation.doc_id, section_key=section.section_key, note=note)
        for annotation in annotations.values()
        for section in annotation.sections
        for note in section.anomalies
    ]


def _annotate_all(
    ctx: agents.AgentContext, docs: list[ParsedDoc], store: Store, run_id: str
) -> tuple[dict[str, DocAnnotation], list[str]]:
    """Annotate every document in parallel, dropping the ones that fail."""
    annotations: dict[str, DocAnnotation] = {}
    dropped: list[str] = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(agents.annotate, ctx, doc): doc for doc in docs}
        for future, doc in futures.items():
            try:
                annotations[doc.doc_id] = future.result()
            except AGENT_FAILURES as error:
                dropped.append(doc.doc_id)
                store.runs.record_stage(run_id, 2, "ANNOTATE", "degraded", f"{doc.doc_id} dropped: {error}")

    odd = sum(annotation.anomaly_count() for annotation in annotations.values())
    detail = f"{len(annotations)} annotated, {len(dropped)} dropped"
    if odd:
        detail += f", {odd} anomal{'y' if odd == 1 else 'ies'} noted in the source filings"
    store.runs.record_stage(run_id, 2, "ANNOTATE", "done" if not dropped else "degraded", detail)
    return annotations, dropped
