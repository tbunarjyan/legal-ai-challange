"""What a lawyer's edits become."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class EditAttribution(BaseModel):
    kind: Literal["slot_value", "fixed_span", "generated_span", "unattributed"]
    element_id: str | None = None
    before: str
    after: str
    note: str = ""


class Amendment(BaseModel):
    """A proposed change to an active template, gathered from lawyer edits.

    Promoted into a new template version only at support >= threshold or on
    explicit approval, so one lawyer's habit cannot silently rewrite the firm
    template.
    """

    amendment_id: str
    template_id: str
    element_id: str
    before: str
    after: str
    support: int = 1
    status: Literal["pending", "approved", "rejected"] = "pending"
