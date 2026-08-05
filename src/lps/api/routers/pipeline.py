"""The two runs that cost money and time: learn and generate.

Both are started as jobs and watched over SSE, because both take long enough that
a browser holding a request open would be the wrong shape - and because the stage
timeline they publish is the useful part of watching.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from lps.api.deps import context
from lps.api.jobs import registry
from lps.api.models import (
    EvaluateRequest,
    GenerateRequest,
    JobHandle,
    JobState,
    LearnRequest,
    template_summary,
)
from lps.evaluation import evaluate_doc_type
from lps.parsing import ParseError, load_doc_type, parse_markdown
from lps.pipeline import generate as run_generate, learn as run_learn
from lps.schemas import CaseFacts
from lps.storage import Store

router = APIRouter(tags=["pipeline"])


@router.post("/learn", response_model=JobHandle)
def learn(request: LearnRequest) -> JobHandle:
    config, store, cache = context(request.provider, request.use_cache)

    if request.source == "corpus":
        try:
            docs = load_doc_type(config.corpus_dir, request.doc_type)
        except (FileNotFoundError, ParseError) as error:
            raise HTTPException(404, str(error)) from error
    else:
        docs = []
        for document in request.documents:
            try:
                docs.append(parse_markdown(document.markdown, document.doc_id, request.doc_type))
            except ParseError as error:
                raise HTTPException(422, f"{document.doc_id}: {error}") from error

    if len(docs) < 2:
        raise HTTPException(422, "At least two documents are needed: one document is a copy, not a pattern.")

    def work(active: Store):
        result = run_learn(docs, config=config, store=active, cache=cache)
        return {
            "run_id": result.run_id,
            "template": template_summary(result.template).model_dump(),
            "coverage": result.qa.coverage,
            "generated_share": result.qa.generated_share,
            "mean_coverage": result.qa.mean_coverage,
            "issues": [
                {"level": issue.level, "element_id": issue.element_id, "message": issue.message}
                for issue in result.qa.corrections() + result.qa.warnings()
            ],
            "conflicts": [conflict.model_dump() for conflict in result.conflicts],
            "source_anomalies": [anomaly.model_dump() for anomaly in result.source_anomalies],
            "dropped_docs": result.dropped_docs,
            "calls_used": result.calls_used,
        }

    job = registry.start("learn", work, store)
    return JobHandle(job_id=job.job_id, kind=job.kind, status=job.status)


@router.post("/generate", response_model=JobHandle)
def generate(request: GenerateRequest) -> JobHandle:
    config, store, cache = context(request.provider, request.use_cache)
    template = store.templates.get(request.template_id)
    if template is None:
        raise HTTPException(404, f"No template '{request.template_id}'.")

    facts = CaseFacts(
        doc_type=template.doc_type,
        values=request.values,
        narrative=request.narrative,
        include_optional=request.include_optional,
    )

    def work(active: Store):
        result = run_generate(template, facts, config=config, store=active, cache=cache)
        return {
            "run_id": result.run_id,
            "document_id": result.document_id,
            "escalated": result.escalated,
            "escalation_reasons": result.escalation_reasons,
            "redrafted": result.redrafted,
            "conflicts": [conflict.model_dump() for conflict in result.conflicts],
            "calls_used": result.calls_used,
            "rendered": result.rendered.model_dump(),
            "validation": result.validation.model_dump(),
            "critique": result.critique.model_dump(),
            "drafts": {key: draft.model_dump() for key, draft in result.drafts.items()},
        }

    job = registry.start("generate", work, store)
    return JobHandle(job_id=job.job_id, kind=job.kind, status=job.status)


@router.post("/evaluate", response_model=JobHandle)
def evaluate(request: EvaluateRequest) -> JobHandle:
    """Leave-one-out reconstruction and the seeded corruption suite.

    A job for the same reason as the others: it learns a template per held-out
    document, so it is the longest run in the system.
    """
    config, store, cache = context(request.provider, request.use_cache)
    facts = _example_facts(config, request.doc_type)

    def work(_: Store):
        return evaluate_doc_type(request.doc_type, facts, config=config, cache=cache).as_dict()

    job = registry.start("evaluate", work, store)
    return JobHandle(job_id=job.job_id, kind=job.kind, status=job.status)


@router.get("/jobs/{job_id}", response_model=JobState)
def read_job(job_id: str) -> JobState:
    job = registry.get(job_id)
    if job is None:
        raise HTTPException(404, f"No job '{job_id}'. Jobs live in the server process and do not survive a restart.")
    return JobState(
        job_id=job.job_id,
        kind=job.kind,
        status=job.status,
        run_id=job.run_id,
        error=job.error,
        started_at=job.started_at,
        result=job.result,
    )


@router.get("/jobs/{job_id}/events")
def stream_job(job_id: str) -> StreamingResponse:
    """Stage events as they happen, then one terminal event.

    `X-Accel-Buffering: no` matters behind a proxy that would otherwise hold the
    stream until it has enough bytes to be worth forwarding - which for a progress
    feed is the whole run.
    """
    job = registry.get(job_id)
    if job is None:
        raise HTTPException(404, f"No job '{job_id}'.")
    return StreamingResponse(
        registry.stream(job),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _example_facts(config, doc_type: str) -> CaseFacts | None:
    """The first example case for this type, which the evaluation drafts against."""
    import yaml

    for path in sorted((config.root / "examples").glob(f"{doc_type}_*.yaml")):
        payload = yaml.safe_load(path.read_text()) or {}
        return CaseFacts(
            doc_type=doc_type,
            values={key: str(value) for key, value in (payload.get("values") or {}).items()},
            narrative={key: str(value) for key, value in (payload.get("narrative") or {}).items()},
            include_optional=[str(item) for item in (payload.get("include_optional") or [])],
        )
    return None
