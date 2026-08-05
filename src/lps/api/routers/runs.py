"""The audit trail: every run, its stage timeline, and its per-call trace."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lps.api.deps import context
from lps.api.models import CallRow, RunDetail, RunSummary, StageRow

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=list[RunSummary])
def list_runs(limit: int = 100) -> list[RunSummary]:
    _, store, _ = context()
    return [_summary(row) for row in store.runs.list(limit=limit)]


@router.get("/{run_id}", response_model=RunDetail)
def read_run(run_id: str) -> RunDetail:
    _, store, _ = context()
    row = store.runs.get(run_id)
    if row is None:
        raise HTTPException(404, f"No run '{run_id}'.")

    return RunDetail(
        run=_summary(row),
        stages=[
            StageRow(
                position=stage["position"],
                stage=stage["stage"],
                status=stage["status"],
                detail=stage["detail"] or "",
                at=stage["at"] or "",
            )
            for stage in store.runs.stages(run_id)
        ],
        calls=[
            CallRow(
                role=call["role"],
                model=call["model"],
                prompt_version=call["prompt_version"] or "",
                prompt_hash=call["prompt_hash"] or "",
                cache_hit=bool(call["cache_hit"]),
                attempts=call["attempts"] or 0,
                latency_ms=call["latency_ms"] or 0,
                ok=bool(call["ok"]),
                error=call["error"] or "",
                raw=call["raw"] or "",
                at=call["at"] or "",
            )
            for call in store.runs.calls(run_id)
        ],
        conflicts=store.runs.conflicts(run_id),
    )


def _summary(row) -> RunSummary:
    return RunSummary(
        run_id=row["run_id"],
        kind=row["kind"],
        doc_type=row["doc_type"],
        status=row["status"],
        calls_used=row["calls_used"] or 0,
        summary=row["summary"] or "",
        started_at=row["started_at"] or "",
        finished_at=row["finished_at"],
    )
