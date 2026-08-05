"""What an evaluation run produces.

Kept separate from the measuring code so the CLI, the API and the JSON on disk all
read the same structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class HoldoutResult:
    """One document held out of learning, then measured against the template."""

    doc_id: str
    learned_from: list[str]
    line_recall: float  # source lines the template reproduces, modulo slot values
    slot_recall: float  # required slot lines that found their line in this document
    intake_sufficiency: float  # required variables this document could actually fill
    unfilled: list[str] = field(default_factory=list)
    type_conformance: float = 1.0
    type_failures: list[str] = field(default_factory=list)
    citation_recall: float = 1.0
    unknown_citations: list[str] = field(default_factory=list)
    # Elements that two different lines of this document both matched, which means
    # one element is standing in for two clauses. See holdout._collisions.
    collisions: list[str] = field(default_factory=list)
    # The subset of those on elements the variant pass merged, so a threshold can be
    # calibrated against the harm it did rather than against harm it inherited.
    merged_collisions: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "learned_from": self.learned_from,
            "line_recall": round(self.line_recall, 4),
            "slot_recall": round(self.slot_recall, 4),
            "intake_sufficiency": round(self.intake_sufficiency, 4),
            "unfilled": self.unfilled,
            "type_conformance": round(self.type_conformance, 4),
            "type_failures": self.type_failures,
            "citation_recall": round(self.citation_recall, 4),
            "unknown_citations": self.unknown_citations,
            "collisions": self.collisions,
            "merged_collisions": self.merged_collisions,
        }


@dataclass
class CorruptionResult:
    """One seeded defect, and whether the checks caught it."""

    name: str
    expected_check: str
    detected: bool
    severity: str = ""
    message: str = ""

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "expected_check": self.expected_check,
            "detected": self.detected,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass
class DocTypeReport:
    doc_type: str
    template_id: str
    in_sample_coverage: float = 0.0
    holdouts: list[HoldoutResult] = field(default_factory=list)
    corruptions: list[CorruptionResult] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    # Caveats about how a number was produced, as opposed to work not done.
    notes: list[str] = field(default_factory=list)

    def mean(self, attribute: str) -> float:
        values = [getattr(result, attribute) for result in self.holdouts]
        return sum(values) / len(values) if values else 0.0

    @property
    def detection_rate(self) -> float:
        if not self.corruptions:
            return 0.0
        return sum(1 for result in self.corruptions if result.detected) / len(self.corruptions)

    @property
    def missed(self) -> list[CorruptionResult]:
        return [result for result in self.corruptions if not result.detected]

    def as_dict(self) -> dict:
        return {
            "doc_type": self.doc_type,
            "template_id": self.template_id,
            "in_sample_coverage": round(self.in_sample_coverage, 4),
            "means": {
                name: round(self.mean(name), 4)
                for name in ("line_recall", "slot_recall", "intake_sufficiency", "type_conformance", "citation_recall")
            },
            "detection_rate": round(self.detection_rate, 4),
            "holdouts": [result.as_dict() for result in self.holdouts],
            "corruptions": [result.as_dict() for result in self.corruptions],
            "skipped": self.skipped,
            "notes": self.notes,
        }


@dataclass
class EvalReport:
    reports: list[DocTypeReport] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"doc_types": [report.as_dict() for report in self.reports]}
