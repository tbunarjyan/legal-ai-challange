"""Learn-time quality assurance. Deterministic.

Two jobs:

  1. Hold the synthesiser to the evidence. A fixed span whose text does not appear
     in any source document is not boilerplate the firm uses, it is invention, so
     it is corrected here rather than trusted. A span claiming full support that
     is not actually in every document is demoted and its support corrected.

  2. Say how much of each source document the template can account for, by
     matching source lines against the template's fixed text and slot patterns.
     That number is the honest answer to "did we actually learn this corpus?".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from lps.conflicts import CORPUS, SYNTHESIZER, resolve
from lps.schemas import ConflictEvent, FixedSpan, ParsedDoc, Support, Template, VariableSpec
from lps.templating.blocks import presence
from lps.templating.matching import LineMatcher


@dataclass
class QAIssue:
    level: str  # "corrected" | "warning"
    element_id: str
    message: str


@dataclass
class QAReport:
    issues: list[QAIssue] = field(default_factory=list)
    coverage: dict[str, float] = field(default_factory=dict)
    generated_share: dict[str, float] = field(default_factory=dict)
    conflicts: list[ConflictEvent] = field(default_factory=list)

    @property
    def mean_coverage(self) -> float:
        return sum(self.coverage.values()) / len(self.coverage) if self.coverage else 0.0

    def corrections(self) -> list[QAIssue]:
        return [issue for issue in self.issues if issue.level == "corrected"]

    def warnings(self) -> list[QAIssue]:
        return [issue for issue in self.issues if issue.level == "warning"]

    def _override(self, element_id: str, reason: str, *, level: str = "corrected") -> None:
        """The corpus overruled the synthesizer; record both the issue and the conflict."""
        self.issues.append(QAIssue(level, element_id, reason))
        self.conflicts.append(
            resolve(
                stage="TEMPLATE_QA",
                winner=CORPUS,
                loser=SYNTHESIZER,
                subject=element_id,
                reason=reason,
            )
        )


def run_template_qa(template: Template, docs: list[ParsedDoc]) -> QAReport:
    """Check and, where evidence demands it, correct the template in place."""
    report = QAReport()
    corpus_lines = {
        doc.doc_id: {line.text.strip() for section in doc.sections for line in section.lines}
        for doc in docs
    }

    check_fixed_spans(template, corpus_lines, report)
    check_merged_variables(template, report)
    measure_coverage(template, docs, report)
    return report


def check_fixed_spans(template: Template, corpus_lines: dict[str, set[str]], report: QAReport) -> None:
    total = len(corpus_lines)

    for _, block in template.blocks():
        if not isinstance(block, FixedSpan):
            continue

        holders = [doc_id for doc_id, lines in corpus_lines.items() if block.text.strip() in lines]

        if not holders:
            # The synthesiser proposed wording nobody wrote. Fall back to an
            # observed variant if there is one, otherwise flag it loudly.
            observed = next(
                (
                    variant
                    for variant in block.variants
                    if any(variant.strip() in lines for lines in corpus_lines.values())
                ),
                None,
            )
            if observed:
                report._override(
                    block.element_id,
                    f"Replaced unsourced wording with the observed variant {observed!r}.",
                )
                block.text = observed
                holders = [doc_id for doc_id, lines in corpus_lines.items() if observed.strip() in lines]
            else:
                block.protection = "preferred"
                block.needs_review = True
                report._override(
                    block.element_id,
                    "Fixed text does not appear in any source document; unlocked and flagged.",
                    level="warning",
                )
                continue

        if len(holders) != block.support.count:
            # Support decides whether this is the firm's default wording, so the
            # corrected count has to move `presence` with it.
            block.support = Support(count=len(holders), total=total)
            demoted = presence(len(holders), total)
            note = "" if demoted == block.presence else f" Now {demoted} in the default document."
            block.presence = demoted  # type: ignore[assignment]
            report._override(
                block.element_id,
                f"Support corrected to {len(holders)}/{total}.{note}",
            )

        if block.protection == "locked" and len(holders) < total:
            # Locking is a claim that the firm always writes this. Partial support
            # contradicts the claim, so evidence wins and a human decides.
            block.protection = "preferred"
            block.needs_review = True
            report._override(
                block.element_id,
                f"Unlocked: present in only {len(holders)}/{total} documents. Flagged for review.",
            )


def check_merged_variables(template: Template, report: QAReport) -> None:
    """Report the merges the builder refused, and their evidence.

    The synthesiser can put two values under one name. Where a source document had
    already given that name a different value, the builder keeps the second value in
    its own field instead of merging; that decision is recorded on the spec and
    surfaced here with the documents that forced it, so a reviewer can see whether
    the two really are separate fields or the naming needs fixing.
    """
    for name, spec in template.variables.items():
        if not spec.split_from:
            continue
        sibling = template.variables.get(spec.split_from)
        detail = _disagreement(sibling, spec) if sibling else ""
        report._override(
            name,
            f"The synthesiser named this {spec.split_from!r}, which the documents "
            f"contradict{detail}. Kept as a separate field.",
            level="warning",
        )


def _disagreement(sibling: VariableSpec, spec: VariableSpec) -> str:
    """The documents where the two values differ, which is why they stayed apart."""
    theirs = {example.doc_id: example.value for example in sibling.examples}
    clashes = [
        f"{example.doc_id}: {theirs[example.doc_id]!r} vs {example.value!r}"
        for example in spec.examples
        if example.doc_id in theirs and theirs[example.doc_id] != example.value
    ]
    return f" ({'; '.join(clashes)})" if clashes else ""


def measure_coverage(template: Template, docs: list[ParsedDoc], report: QAReport) -> None:
    matcher = LineMatcher(template)

    for doc in docs:
        lines = [line.text.strip() for section in doc.sections for line in section.lines]
        if not lines:
            continue
        matched = sum(1 for line in lines if matcher.match(line).matched)
        report.coverage[doc.doc_id] = matched / len(lines)
        report.generated_share[doc.doc_id] = 1 - (matched / len(lines))
