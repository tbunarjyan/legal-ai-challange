"""Persistence: templates, runs, traces, generated documents, feedback.

  database  - the connection, in WAL mode because the UI reads while a run writes.
  templates / runs / documents / feedback - one repository per artifact.
  store     - the facade the pipeline and the UI hold.
  cache     - the file-backed model-call cache, committed to the repo.
"""

from __future__ import annotations

from lps.storage.cache import FileCache, NullCache
from lps.storage.database import Database, now
from lps.storage.documents import DocumentRepository
from lps.storage.feedback import FeedbackRepository
from lps.storage.runs import RunRepository
from lps.storage.store import Store
from lps.storage.templates import TemplateRepository

__all__ = [
    "Database",
    "DocumentRepository",
    "FeedbackRepository",
    "FileCache",
    "NullCache",
    "RunRepository",
    "Store",
    "TemplateRepository",
    "now",
]
