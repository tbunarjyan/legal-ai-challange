"""What the deterministic parser produces from a source document."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DocLine(BaseModel):
    """A content line with its 1-based source line number, kept for provenance."""

    number: int
    text: str


class Section(BaseModel):
    """One heading and the lines beneath it, excluding nested headings."""

    title: str
    key: str  # normalised title, used to align the same section across documents
    level: int
    order_index: int
    start_line: int
    lines: list[DocLine] = Field(default_factory=list)

    def texts(self) -> list[str]:
        return [line.text for line in self.lines]


class ParsedDoc(BaseModel):
    doc_id: str
    doc_type: str
    path: str
    title: str
    metadata: dict[str, str] = Field(default_factory=dict)  # Case No., Court, Date Filed
    parties: dict[str, dict[str, str]] = Field(default_factory=dict)  # plaintiff/defendant blocks
    sections: list[Section] = Field(default_factory=list)
    # snake_case field name -> the label as written, so output can be rendered
    # with the firm's own wording ("case_no" -> "Case No.").
    labels: dict[str, str] = Field(default_factory=dict)

    def section(self, key: str) -> Section | None:
        for section in self.sections:
            if section.key == key:
                return section
        return None

    def entity_values(self) -> dict[str, str]:
        """Known literal values for this document, used to mask body text."""
        values = dict(self.metadata)
        for party, fields in self.parties.items():
            for field_name, value in fields.items():
                values[f"{party}_{field_name}"] = value
        return values
