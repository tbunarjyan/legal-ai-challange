"""Case intake and rendered output."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CaseFacts(BaseModel):
    """Input for one new document. Slot values plus free-text circumstances."""

    doc_type: str
    values: dict[str, str] = Field(default_factory=dict)
    narrative: dict[str, str] = Field(default_factory=dict)
    # Minority clauses this case switches on. The template keeps them but leaves
    # them out by default, so including one is a decision recorded with the case.
    include_optional: list[str] = Field(default_factory=list)

    def fact_ids(self) -> list[str]:
        return sorted(self.values) + sorted(self.narrative)

    def get(self, name: str, default: str = "") -> str:
        return self.values.get(name, self.narrative.get(name, default))

    def with_values(self, extra: dict[str, str]) -> "CaseFacts":
        """A copy carrying computed values, leaving the lawyer's intake untouched."""
        merged = self.model_copy(deep=True)
        merged.values.update(extra)
        return merged


class ProvenanceEntry(BaseModel):
    """Which template element produced which lines of the output."""

    element_id: str
    section_id: str
    kind: str
    start_line: int
    end_line: int


class RenderedDoc(BaseModel):
    text: str
    provenance: list[ProvenanceEntry] = Field(default_factory=list)
    degraded: list[str] = Field(default_factory=list)  # element_ids that failed to draft
    computed: dict[str, str] = Field(default_factory=dict)  # variable -> value derived at render time

    def lines_of(self, section_id: str) -> list[str]:
        """The rendered lines one section produced, via provenance."""
        lines = self.text.splitlines()
        numbers = sorted(
            {
                number
                for entry in self.provenance
                if entry.section_id == section_id
                for number in range(entry.start_line, entry.end_line + 1)
            }
        )
        return [lines[number - 1] for number in numbers if 0 < number <= len(lines)]

    def element_at(self, line_number: int) -> ProvenanceEntry | None:
        for entry in self.provenance:
            if entry.start_line <= line_number <= entry.end_line:
                return entry
        return None
