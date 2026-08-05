"""Runs, their stage timeline and their per-call trace.

Every run writes a stage row as it happens, so a failed run leaves a readable
history rather than only an exception.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from lps.observability import StageEvent, run_log
from lps.provider import CallRecord
from lps.schemas import ConflictEvent
from lps.storage.database import Database, now

StageListener = Callable[[StageEvent], None]


class RunRepository:
    def __init__(self, db: Database):
        self.db = db
        self._listener: StageListener | None = None

    @contextmanager
    def observing(self, listener: StageListener) -> Iterator[None]:
        """Watch the stages of whatever runs inside this block.

        Scoped rather than assigned, so a caller that wants to show progress - a
        job streaming to a browser does - cannot leave a stale callback behind on
        a store that outlives the request it was made for.
        """
        previous = self._listener
        self._listener = listener
        try:
            yield
        finally:
            self._listener = previous

    def create(self, run_id: str, kind: str, doc_type: str) -> None:
        self.db.write(
            "INSERT OR REPLACE INTO runs (run_id, kind, doc_type, status, started_at) VALUES (?, ?, ?, ?, ?)",
            (run_id, kind, doc_type, "running", now()),
        )

    def record_stage(self, run_id: str, position: int, stage: str, status: str, detail: str = "") -> None:
        self.db.write(
            "INSERT INTO run_stages (run_id, position, stage, status, detail, at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, position, stage, status, detail, now()),
        )
        run_log.log(
            _severity(status), "%s %-15s %-8s %s", run_id, stage, status, detail
        )
        if self._listener:
            self._listener(StageEvent(run_id, position, stage, status, detail))

    def finish(self, run_id: str, status: str, calls_used: int = 0, summary: str = "") -> None:
        self.db.write(
            "UPDATE runs SET status = ?, finished_at = ?, calls_used = ?, summary = ? WHERE run_id = ?",
            (status, now(), calls_used, summary, run_id),
        )

    def list(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,))

    def get(self, run_id: str) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM runs WHERE run_id = ?", (run_id,))

    def stages(self, run_id: str) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM run_stages WHERE run_id = ? ORDER BY position, at", (run_id,))

    def record_call(self, record: CallRecord) -> None:
        self.db.write(
            "INSERT INTO calls (run_id, role, model, prompt_version, prompt_hash, cache_hit, attempts,"
            " latency_ms, ok, error, raw, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.run_id,
                record.role,
                record.model,
                record.prompt_version,
                record.prompt_hash,
                int(record.cache_hit),
                record.attempts,
                record.latency_ms,
                int(record.ok),
                record.error,
                record.raw,
                now(),
            ),
        )

    def calls(self, run_id: str) -> list[sqlite3.Row]:
        return self.db.query("SELECT * FROM calls WHERE run_id = ? ORDER BY at", (run_id,))

    def record_conflicts(self, run_id: str, conflicts: list[ConflictEvent]) -> None:
        for conflict in conflicts:
            self.db.write(
                "INSERT INTO run_conflicts (run_id, stage, winner, loser, subject, reason, rank, at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    conflict.stage,
                    conflict.winner,
                    conflict.loser,
                    conflict.subject,
                    conflict.reason,
                    conflict.rank,
                    now(),
                ),
            )

    def conflicts(self, run_id: str) -> list[ConflictEvent]:
        rows = self.db.query("SELECT * FROM run_conflicts WHERE run_id = ? ORDER BY rank, at", (run_id,))
        return [
            ConflictEvent(
                stage=row["stage"],
                winner=row["winner"],
                loser=row["loser"],
                subject=row["subject"],
                reason=row["reason"],
                rank=row["rank"],
            )
            for row in rows
        ]


def _severity(status: str) -> int:
    """A degraded or failed stage is the line worth seeing in a quiet terminal."""
    return {"failed": logging.ERROR, "degraded": logging.WARNING}.get(status, logging.INFO)
