"""The generate flow: template + case facts in, a document awaiting review out.

Stages, each recorded: INTAKE, FILL_SLOTS, DRAFT, VALIDATE, CRITIQUE, REDRAFT,
CRITIQUE, REVALIDATE, AWAITING_REVIEW.

The order matters. Deterministic validation runs before the critic is consulted
and again after any redraft, so a model is never the last word on a property that
can be decided. The review stage is unconditional: a clean document is still
escalated to a lawyer, it just carries no reasons.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from lps import agents
from lps.config import Config
from lps.conflicts import CRITIC, DRAFTER, LAWYER, PIPELINE, VALIDATORS, resolve
from lps.provider import Cache
from lps.rendering import render
from lps.schemas import (
    CaseFacts,
    ConflictEvent,
    CritiqueResult,
    DraftedSpan,
    Finding,
    GeneratedSpan,
    RenderedDoc,
    Template,
    ValidationReport,
)
from lps.pipeline.runtime import AGENT_FAILURES, MAX_WORKERS, agent_context
from lps.settings import setting
from lps.storage import Store
from lps.validation import run_checks

MAX_STYLE_EDITS: int = int(setting("agents.max_style_edits"))

# A case facts key of the form "block:<element_id>" pins that span to text the
# lawyer supplies. Exhibit lists and itemised damages come out of the case file,
# so there is nothing for a model to add and no reason to let it try. The value
# OMIT drops the element instead, for the spans a given case has no content for.
PINNED_PREFIX = "block:"
OMIT = "omit"


@dataclass
class GenerateResult:
    run_id: str
    document_id: str
    rendered: RenderedDoc
    validation: ValidationReport
    critique: CritiqueResult
    drafts: dict[str, DraftedSpan] = field(default_factory=dict)
    redrafted: list[str] = field(default_factory=list)
    escalated: bool = False
    escalation_reasons: list[str] = field(default_factory=list)
    conflicts: list[ConflictEvent] = field(default_factory=list)
    calls_used: int = 0


def generate(
    template: Template,
    facts: CaseFacts,
    *,
    config: Config,
    store: Store,
    cache: Cache | None = None,
    run_id: str | None = None,
    excluded_sections: set[str] | None = None,
    included_optional: set[str] | None = None,
) -> GenerateResult:
    spans = template.generated_spans()
    included_optional = included_optional or set(facts.include_optional)
    run_id = run_id or f"gen-{template.doc_type}-{uuid.uuid4().hex[:8]}"
    limit = int(config.budget.get("generate_base_calls", 4)) + 2 * len(spans)
    ctx = agent_context(config, store, cache, run_id, limit)
    runs = store.runs
    conflicts: list[ConflictEvent] = []

    runs.create(run_id, "generate", template.doc_type)
    runs.record_stage(
        run_id, 0, "INTAKE", "done",
        f"{len(facts.values)} value(s), {len(facts.narrative)} narrative field(s)",
    )
    runs.record_stage(run_id, 1, "FILL_SLOTS", "done", "Slot substitution is deterministic; no model involved.")

    drafts, failed = _draft_all(ctx, template, spans, facts, store, run_id)
    omitted = _omitted(facts, spans)
    render_args = {
        "excluded_sections": excluded_sections,
        "excluded_blocks": omitted,
        "included_optional": included_optional,
    }
    rendered = render(template, facts, drafts, **render_args)
    validation = run_checks(template, facts, rendered)
    runs.record_stage(
        run_id, 3, "VALIDATE", "done" if validation.passed else "failed", _summarise_validation(validation)
    )

    # Pinned spans are the lawyer's own words, so the critic is not asked about them.
    drafted_by_model = [draft for draft in drafts.values() if not _is_pinned(draft)]
    critique, critic_failed = _critique(ctx, drafted_by_model, facts, store, run_id)

    # A validator that can name the span at fault is worth a redraft rather than a
    # bare escalation: the drafter is told what the text did wrong and gets the one
    # retry it would have got from the critic.
    validator_findings = _findings_from(validation)
    critic_blockers = _blocking(critique.findings)
    objections = critique.findings + validator_findings
    redraft_ids = sorted(
        {finding.element_id for finding in _blocking(objections) if finding.element_id} | set(failed)
    )
    conflicts.extend(_redraft_conflicts(validator_findings, critic_blockers, failed, redraft_ids))
    redrafted: list[str] = []

    if redraft_ids:
        redrafted = _redraft(ctx, template, spans, facts, drafts, objections, redraft_ids, store, run_id)
        rendered = render(template, facts, drafts, **render_args)
        validation = run_checks(template, facts, rendered)
        critique, critic_failed = _critique(
            ctx, [draft for draft in drafts.values() if not _is_pinned(draft)], facts, store, run_id, position=6
        )
        runs.record_stage(
            run_id, 7, "REVALIDATE", "done" if validation.passed else "failed", _summarise_validation(validation)
        )
    else:
        runs.record_stage(run_id, 5, "REDRAFT", "skipped", "No blocking findings and nothing failed to draft.")

    reasons = _escalation_reasons(validation, critique, rendered, critic_failed)
    conflicts.extend(_escalation_conflicts(validation, critique, critic_failed))

    document_id = f"doc-{run_id}"
    store.documents.save(document_id, run_id, template, facts, rendered, validation)
    await_detail = (
        "Escalated to the lawyer: " + "; ".join(reasons)
        if reasons
        else "Clean; awaiting the mandatory lawyer review."
    )
    if conflicts:
        await_detail += f" · {len(conflicts)} ranked resolution(s) recorded"
    runs.record_stage(run_id, 8, "AWAITING_REVIEW", "done", await_detail)
    runs.record_conflicts(run_id, conflicts)
    runs.finish(
        run_id, "succeeded" if not reasons else "needs_review", ctx.budget.used,
        f"{len(drafts)} span(s) drafted, {len(redrafted)} redrafted, {len(validation.blockers())} blocker(s).",
    )

    return GenerateResult(
        run_id=run_id,
        document_id=document_id,
        rendered=rendered,
        validation=validation,
        critique=critique,
        drafts=drafts,
        redrafted=redrafted,
        escalated=bool(reasons),
        escalation_reasons=reasons,
        conflicts=conflicts,
        calls_used=ctx.budget.used,
    )


def _draft_all(
    ctx: agents.AgentContext,
    template: Template,
    spans: list[GeneratedSpan],
    facts: CaseFacts,
    store: Store,
    run_id: str,
) -> tuple[dict[str, DraftedSpan], list[str]]:
    """Draft every generated span in parallel. A failure leaves a marked gap."""
    drafts: dict[str, DraftedSpan] = {}
    failed: list[str] = []

    pinned = {span.element_id: _pinned_text(facts, span.element_id) for span in spans}
    pinned = {element_id: text for element_id, text in pinned.items() if text and text.lower() != OMIT}
    for element_id, text in pinned.items():
        drafts[element_id] = DraftedSpan(
            element_id=element_id, text=text, facts_used=[f"{PINNED_PREFIX}{element_id}"]
        )

    omitted = _omitted(facts, spans)
    to_draft = [span for span in spans if span.element_id not in pinned and span.element_id not in omitted]

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(
                agents.draft,
                ctx,
                span,
                facts,
                context=template.span_context(span.element_id),
                style_edits=_style_edits(store, template, span.element_id),
            ): span
            for span in to_draft
        }
        for future, span in futures.items():
            try:
                drafts[span.element_id] = future.result()
            except AGENT_FAILURES as error:
                failed.append(span.element_id)
                store.runs.record_stage(run_id, 2, "DRAFT", "degraded", f"{span.element_id} failed: {error}")

    unknown = _unknown_pins(facts, spans)
    if unknown:
        store.runs.record_stage(
            run_id, 2, "DRAFT", "degraded",
            f"case facts pin element(s) this template does not have: {', '.join(unknown)}",
        )

    blank = [element_id for element_id, draft in drafts.items() if not draft.text.strip()]
    store.runs.record_stage(
        run_id, 2, "DRAFT", "done" if not failed else "degraded",
        f"{len(to_draft) - len(failed) - len(blank)} span(s) drafted, {len(pinned)} supplied by the lawyer, "
        f"{len(omitted) + len(blank)} left empty, {len(failed)} failed",
    )
    return drafts, failed


def _pinned_text(facts: CaseFacts, element_id: str) -> str:
    return facts.get(f"{PINNED_PREFIX}{element_id}").strip()


def _omitted(facts: CaseFacts, spans: list[GeneratedSpan]) -> set[str]:
    return {span.element_id for span in spans if _pinned_text(facts, span.element_id).lower() == OMIT}


def _is_pinned(draft: DraftedSpan) -> bool:
    return any(used.startswith(PINNED_PREFIX) for used in draft.facts_used)


def _unknown_pins(facts: CaseFacts, spans: list[GeneratedSpan]) -> list[str]:
    """Pins in the intake that no longer match an element. A stale facts file."""
    known = {span.element_id for span in spans}
    pinned = {
        key[len(PINNED_PREFIX) :]
        for key in list(facts.values) + list(facts.narrative)
        if key.startswith(PINNED_PREFIX)
    }
    return sorted(pinned - known)


def _style_edits(store: Store, template: Template, element_id: str) -> list[dict[str, str]]:
    rows = store.feedback.style_feedback(template.template_id, element_id, limit=MAX_STYLE_EDITS)
    return [{"before": row["before"], "after": row["after"]} for row in rows]


def _critique(
    ctx: agents.AgentContext,
    drafts: list[DraftedSpan],
    facts: CaseFacts,
    store: Store,
    run_id: str,
    position: int = 4,
) -> tuple[CritiqueResult, bool]:
    """Run the critic. A critic failure blocks finalisation rather than passing."""
    try:
        result = agents.critique(ctx, drafts, facts)
    except AGENT_FAILURES as error:
        store.runs.record_stage(run_id, position, "CRITIQUE", "failed", str(error))
        return CritiqueResult(), True

    store.runs.record_stage(
        run_id, position, "CRITIQUE", "done",
        f"{len(result.findings)} finding(s), {len(result.blockers())} blocking",
    )
    return result, False


def _blocking(findings: list[Finding]) -> list[Finding]:
    return [finding for finding in findings if finding.severity == "blocker"]


def _findings_from(validation: ValidationReport) -> list[Finding]:
    """Recast the attributable validation failures as findings a drafter can act on."""
    return [
        Finding(
            element_id=element_id,
            kind="repetition" if result.check == "no_repeated_content" else "style",
            severity=result.severity,
            evidence=result.message,
            suggested_fix=(
                "Write only what this gap asks for. If everything it would say has "
                "already been said, return an empty text."
            ),
        )
        for result in validation.results
        if not result.passed
        for element_id in result.elements
    ]


def _redraft(
    ctx: agents.AgentContext,
    template: Template,
    spans: list[GeneratedSpan],
    facts: CaseFacts,
    drafts: dict[str, DraftedSpan],
    objections: list[Finding],
    redraft_ids: list[str],
    store: Store,
    run_id: str,
) -> list[str]:
    """One targeted redraft of the flagged spans, carrying the findings."""
    by_id = {span.element_id: span for span in spans}
    redrafted: list[str] = []

    for element_id in redraft_ids:
        span = by_id.get(element_id)
        if span is None:
            continue
        findings = [finding for finding in _blocking(objections) if finding.element_id == element_id]
        previous = drafts.get(element_id)
        try:
            drafts[element_id] = agents.draft(
                ctx,
                span,
                facts,
                context=template.span_context(element_id),
                previous_text=previous.text if previous else None,
                findings=findings,
                style_edits=_style_edits(store, template, element_id),
            )
            redrafted.append(element_id)
        except AGENT_FAILURES as error:
            store.runs.record_stage(run_id, 5, "REDRAFT", "degraded", f"{element_id} failed: {error}")

    store.runs.record_stage(run_id, 5, "REDRAFT", "done", f"{len(redrafted)} span(s) redrafted once")
    return redrafted


def _escalation_reasons(
    validation: ValidationReport, critique: CritiqueResult, rendered: RenderedDoc, critic_failed: bool
) -> list[str]:
    reasons: list[str] = []
    for blocker in validation.blockers():
        reasons.append(f"validator '{blocker.check}': {blocker.message}")
    for finding in critique.blockers():
        reasons.append(f"critic '{finding.kind}' on {finding.element_id}: {finding.evidence}")
    if rendered.degraded:
        reasons.append(f"sections left incomplete: {', '.join(rendered.degraded)}")
    if critic_failed:
        reasons.append("the critic did not run, so this draft is unreviewed by QA")
    return reasons


def _redraft_conflicts(
    validator_findings: list[Finding],
    critic_blockers: list[Finding],
    failed: list[str],
    redraft_ids: list[str],
) -> list[ConflictEvent]:
    """Who forced the one allowed redraft: validators, critic, or a failed draft."""
    events: list[ConflictEvent] = []
    critic_ids = {finding.element_id for finding in critic_blockers if finding.element_id}
    validator_ids = {finding.element_id for finding in _blocking(validator_findings) if finding.element_id}

    for element_id in redraft_ids:
        if element_id in failed:
            events.append(
                resolve(
                    stage="REDRAFT",
                    winner=PIPELINE,
                    loser=DRAFTER,
                    subject=element_id,
                    reason="Drafting failed; one redraft attempted.",
                )
            )
        elif element_id in validator_ids:
            events.append(
                resolve(
                    stage="REDRAFT",
                    winner=VALIDATORS,
                    loser=DRAFTER,
                    subject=element_id,
                    reason="Deterministic check blocked this span; drafter redrafts once.",
                )
            )
        elif element_id in critic_ids:
            events.append(
                resolve(
                    stage="REDRAFT",
                    winner=CRITIC,
                    loser=DRAFTER,
                    subject=element_id,
                    reason="Critic blocker on this span; drafter redrafts once.",
                )
            )
    return events


def _escalation_conflicts(
    validation: ValidationReport, critique: CritiqueResult, critic_failed: bool
) -> list[ConflictEvent]:
    """Final ranked resolutions that still need a human after the one redraft."""
    events: list[ConflictEvent] = []
    critic_clean = not critique.blockers() and not critic_failed

    for blocker in validation.blockers():
        subject = blocker.check
        if blocker.elements:
            subject = f"{blocker.check}:{','.join(blocker.elements[:3])}"
        events.append(
            resolve(
                stage="AWAITING_REVIEW",
                winner=VALIDATORS,
                loser=CRITIC if critic_clean else DRAFTER,
                subject=subject,
                reason=blocker.message,
            )
        )
    for finding in critique.blockers():
        events.append(
            resolve(
                stage="AWAITING_REVIEW",
                winner=CRITIC,
                loser=DRAFTER,
                subject=finding.element_id or finding.kind,
                reason=finding.evidence,
            )
        )
    if critic_failed:
        events.append(
            resolve(
                stage="AWAITING_REVIEW",
                winner=LAWYER,
                loser=CRITIC,
                subject="critique",
                reason="Critic did not run; draft escalated as unreviewed.",
            )
        )
    return events


def _summarise_validation(validation: ValidationReport) -> str:
    passed = sum(1 for result in validation.results if result.passed)
    return (
        f"{passed}/{len(validation.results)} check(s) passed, "
        f"{len(validation.blockers())} blocker(s), {len(validation.warnings())} warning(s)"
    )
