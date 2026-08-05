"""Template versions. Append-only: an active template is never mutated."""

from __future__ import annotations

import sqlite3

from lps.schemas import Template
from lps.storage.database import Database, now


class TemplateRepository:
    def __init__(self, db: Database):
        self.db = db

    def save(self, template: Template) -> None:
        self.db.write(
            "INSERT OR REPLACE INTO templates (template_id, doc_type, version, status, created_at, body)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                template.template_id,
                template.doc_type,
                template.version,
                template.status,
                template.created_at or now(),
                template.model_dump_json(),
            ),
        )

    def get(self, template_id: str) -> Template | None:
        row = self.db.one("SELECT body FROM templates WHERE template_id = ?", (template_id,))
        return Template.model_validate_json(row["body"]) if row else None

    def latest(self, doc_type: str, status: str | None = None) -> Template | None:
        query = "SELECT body FROM templates WHERE doc_type = ?"
        params: list[str] = [doc_type]
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY version DESC LIMIT 1"
        row = self.db.one(query, tuple(params))
        return Template.model_validate_json(row["body"]) if row else None

    def next_version(self, doc_type: str) -> int:
        row = self.db.one("SELECT MAX(version) AS latest FROM templates WHERE doc_type = ?", (doc_type,))
        return ((row["latest"] if row else None) or 0) + 1

    def list(self) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT template_id, doc_type, version, status, created_at FROM templates"
            " ORDER BY doc_type, version DESC"
        )

    def activate(self, template_id: str, approved_by: str) -> Template | None:
        template = self.get(template_id)
        if template is None:
            return None
        template.status = "active"
        template.approved_by = approved_by
        self.save(template)
        return template
