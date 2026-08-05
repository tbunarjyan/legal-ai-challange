"""Generated documents, and what the lawyer filed instead."""

from __future__ import annotations

import sqlite3

from lps.schemas import CaseFacts, RenderedDoc, Template, ValidationReport
from lps.storage.database import Database, now


class DocumentRepository:
    def __init__(self, db: Database):
        self.db = db

    def save(
        self,
        document_id: str,
        run_id: str,
        template: Template,
        facts: CaseFacts,
        rendered: RenderedDoc,
        validation: ValidationReport,
    ) -> None:
        self.db.write(
            "INSERT OR REPLACE INTO documents (document_id, run_id, template_id, doc_type, facts,"
            " generated, rendered, final, validation, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, ?)",
            (
                document_id,
                run_id,
                template.template_id,
                template.doc_type,
                facts.model_dump_json(),
                rendered.text,
                rendered.model_dump_json(),
                validation.model_dump_json(),
                now(),
            ),
        )

    def save_final_text(self, document_id: str, final_text: str) -> None:
        self.db.write("UPDATE documents SET final = ? WHERE document_id = ?", (final_text, document_id))

    def get(self, document_id: str) -> sqlite3.Row | None:
        return self.db.one("SELECT * FROM documents WHERE document_id = ?", (document_id,))

    def rendered(self, document_id: str) -> RenderedDoc | None:
        """The rendered document with its provenance map, as generated."""
        row = self.db.one("SELECT rendered FROM documents WHERE document_id = ?", (document_id,))
        return RenderedDoc.model_validate_json(row["rendered"]) if row else None

    def facts(self, document_id: str) -> CaseFacts | None:
        row = self.db.one("SELECT facts FROM documents WHERE document_id = ?", (document_id,))
        return CaseFacts.model_validate_json(row["facts"]) if row else None

    def list(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT document_id, run_id, template_id, doc_type, created_at FROM documents"
            " ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
