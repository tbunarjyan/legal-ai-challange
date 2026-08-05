"""Proposed amendments and style exemplars gathered from lawyer edits."""

from __future__ import annotations

import sqlite3

from lps.schemas import Amendment
from lps.storage.database import Database, now


class FeedbackRepository:
    def __init__(self, db: Database):
        self.db = db

    def upsert_amendment(self, amendment: Amendment) -> Amendment:
        """Record a proposed change, incrementing support when it repeats.

        Support is what gates promotion into a new template version, so one
        lawyer's habit cannot silently rewrite the firm's template.
        """
        row = self.db.one(
            "SELECT amendment_id, support FROM amendments WHERE template_id = ? AND element_id = ? AND after = ?",
            (amendment.template_id, amendment.element_id, amendment.after),
        )

        if row:
            support = row["support"] + 1
            self.db.write(
                "UPDATE amendments SET support = ?, updated_at = ? WHERE amendment_id = ?",
                (support, now(), row["amendment_id"]),
            )
            amendment.amendment_id = row["amendment_id"]
            amendment.support = support
            return amendment

        self.db.write(
            "INSERT INTO amendments (amendment_id, template_id, element_id, before, after, support, status,"
            " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                amendment.amendment_id,
                amendment.template_id,
                amendment.element_id,
                amendment.before,
                amendment.after,
                amendment.support,
                amendment.status,
                now(),
            ),
        )
        return amendment

    def list_amendments(self, template_id: str | None = None) -> list[sqlite3.Row]:
        if template_id:
            return self.db.query(
                "SELECT * FROM amendments WHERE template_id = ? ORDER BY support DESC", (template_id,)
            )
        return self.db.query("SELECT * FROM amendments ORDER BY support DESC")

    def set_amendment_status(self, amendment_id: str, status: str) -> None:
        self.db.write(
            "UPDATE amendments SET status = ?, updated_at = ? WHERE amendment_id = ?",
            (status, now(), amendment_id),
        )

    def add_slot_correction(self, template_id: str, element_id: str, before: str, after: str) -> None:
        self.db.write(
            "INSERT INTO slot_corrections (template_id, element_id, before, after, at) VALUES (?, ?, ?, ?, ?)",
            (template_id, element_id, before, after, now()),
        )

    def slot_corrections(self, template_id: str) -> list[sqlite3.Row]:
        """Corrections per element, most-corrected first.

        Rolled up rather than listed raw: one wrong date is a typo, the same slot
        corrected on every document is a defect in the intake.
        """
        return self.db.query(
            "SELECT element_id, COUNT(*) AS corrections, MAX(at) AS last_at,"
            " MAX(before) AS before, MAX(after) AS after"
            " FROM slot_corrections WHERE template_id = ?"
            " GROUP BY element_id ORDER BY corrections DESC, last_at DESC",
            (template_id,),
        )

    def add_style_feedback(self, template_id: str, element_id: str, before: str, after: str) -> None:
        self.db.write(
            "INSERT INTO style_feedback (template_id, element_id, before, after, at) VALUES (?, ?, ?, ?, ?)",
            (template_id, element_id, before, after, now()),
        )

    def style_feedback(self, template_id: str, element_id: str, limit: int = 3) -> list[sqlite3.Row]:
        return self.db.query(
            "SELECT before, after FROM style_feedback WHERE template_id = ? AND element_id = ?"
            " ORDER BY at DESC LIMIT ?",
            (template_id, element_id, limit),
        )
