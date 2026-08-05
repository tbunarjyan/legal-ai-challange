"""The one object the rest of the system holds.

Stage-scoped writers: only the learn flow writes templates, only the feedback flow
writes amendments. Grouping the queries per artifact keeps that visible in the
call sites, which read as `store.templates.save(...)` and
`store.feedback.upsert_amendment(...)`.
"""

from __future__ import annotations

from pathlib import Path

from lps.provider import CallRecord
from lps.storage.database import Database
from lps.storage.documents import DocumentRepository
from lps.storage.feedback import FeedbackRepository
from lps.storage.runs import RunRepository
from lps.storage.templates import TemplateRepository


class Store:
    def __init__(self, db_path: Path):
        self.db = Database(db_path)
        self.templates = TemplateRepository(self.db)
        self.runs = RunRepository(self.db)
        self.documents = DocumentRepository(self.db)
        self.feedback = FeedbackRepository(self.db)

    @property
    def db_path(self) -> Path:
        return self.db.path

    def record_call(self, record: CallRecord) -> None:
        """The Recorder protocol, so a Store can be handed to the contract layer."""
        self.runs.record_call(record)

    def close(self) -> None:
        self.db.close()
