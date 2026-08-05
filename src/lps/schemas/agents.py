"""Agent inputs and outputs.

Every one of these is shape-validated before it is allowed to affect anything,
which is the whole reason the contract layer exists. Shape is not truth, so the
fields that carry claims rather than structure are checked again by the code that
consumes them: a canonical phrase against the corpus, a lock against support, a
`facts_used` key against the case file. Where a field is only shape-validated, the
consumer treats it as a proposal.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from lps.schemas.template import VariableType

# Closed set. The annotator picks from these; anything else fails validation.
SectionRole = Literal[
    "header_metadata",
    "plaintiff_identification",
    "defendant_identification",
    "claim_container",
    "factual_background",
    "legal_grounds",
    "damages_itemisation",
    "relief_sought",
    "evidence_documents",
    "witnesses",
    "conclusion",
    "signature_block",
    "other",
]


class SectionAnnotation(BaseModel):
    section_key: str
    role: SectionRole
    protected_candidates: list[str] = Field(default_factory=list)
    anomalies: list[str] = Field(default_factory=list)


class DocAnnotation(BaseModel):
    doc_id: str
    sections: list[SectionAnnotation] = Field(default_factory=list)

    def anomaly_count(self) -> int:
        return sum(len(section.anomalies) for section in self.sections)

    def role_of(self, section_key: str) -> str | None:
        for annotation in self.sections:
            if annotation.section_key == section_key:
                return annotation.role
        return None


class SourceAnomaly(BaseModel):
    """Something the annotator found odd in a source filing.

    A defect in the corpus, not in the template learned from it. Carried to the
    review screen because a firm's own filings are the one input this system cannot
    check for itself.
    """

    doc_id: str
    section_key: str
    note: str


class SynthesisResult(BaseModel):
    """The synthesiser's job: naming and phrasing, not structure.

    Structure comes from the deterministic induction step. The model renames
    generically-detected variables, types them, writes drafting instructions and
    picks a canonical phrasing among observed variants. Keeping its output this
    small is what makes it reliable without a JSON-schema-constrained decoder.
    """

    variable_names: dict[str, str] = Field(default_factory=dict)  # induced -> meaningful
    variable_types: dict[str, VariableType] = Field(default_factory=dict)
    derivations: dict[str, str] = Field(default_factory=dict)
    section_instructions: dict[str, str] = Field(default_factory=dict)
    section_constraints: dict[str, list[str]] = Field(default_factory=dict)
    locked_element_ids: list[str] = Field(default_factory=list)
    canonical_phrases: dict[str, str] = Field(default_factory=dict)  # element_id -> text


class DraftedSpan(BaseModel):
    element_id: str
    text: str
    facts_used: list[str] = Field(default_factory=list)


class Finding(BaseModel):
    element_id: str | None = None
    # "repetition" is raised by the validator rather than the critic: it is decided
    # against the rendered text, and it travels as a Finding only so that a redraft
    # can be told what was wrong in the same shape as a critic's objection.
    kind: Literal["unsupported_fact", "contradiction", "style", "legal_overreach", "repetition"]
    severity: Literal["blocker", "warning"]
    evidence: str
    suggested_fix: str | None = None


class CritiqueResult(BaseModel):
    findings: list[Finding] = Field(default_factory=list)

    def blockers(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "blocker"]
