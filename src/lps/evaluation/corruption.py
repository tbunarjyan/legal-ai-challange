"""Seeded corruption: does the QA layer catch defects we know are there?

A validator suite that has only ever seen clean documents is untested. Each
corruption below introduces one specific defect into a document that passed, and
the evaluation asserts that the check responsible reports it. A corruption that
goes undetected is a hole in the guardrails, and is reported as one.

Text corruptions edit the finished document. Fact corruptions edit the intake,
which is enough for the checks that read values rather than prose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from lps.schemas import CaseFacts, RenderedDoc, Template
from lps.validation import SUBTOTAL, TOTAL, run_checks
from lps.validation.checks.repetition import sentences
from lps.evaluation.report import CorruptionResult

Corrupted = tuple[CaseFacts, RenderedDoc] | None
Corruptor = Callable[[Template, CaseFacts, RenderedDoc], Corrupted]

MONEY_IN_LINE = re.compile(r"€\s?\d(?:[\d.,]*\d)?")
LETTERED_ITEM = re.compile(r"^-\s+[A-Z]\.\s")


@dataclass
class Corruption:
    name: str
    expected_check: str
    description: str
    corrupt: Corruptor


def run_suite(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> list[CorruptionResult]:
    """Apply every applicable corruption and report what the checks made of it."""
    results: list[CorruptionResult] = []

    for corruption in SUITE:
        corrupted = corruption.corrupt(template, facts, rendered)
        if corrupted is None:
            continue  # this document type has nothing to corrupt this way
        bad_facts, bad_rendered = corrupted
        report = run_checks(template, bad_facts, bad_rendered)
        failures = [result for result in report.results if not result.passed]
        caught = next((result for result in failures if result.check == corruption.expected_check), None)
        results.append(
            CorruptionResult(
                name=corruption.name,
                expected_check=corruption.expected_check,
                detected=caught is not None,
                severity=caught.severity if caught else "",
                message=caught.message
                if caught
                else "; ".join(f"{f.check}: {f.message}" for f in failures) or "no check reported anything",
            )
        )

    return results


def _with_text(facts: CaseFacts, rendered: RenderedDoc, text: str) -> Corrupted:
    return facts, rendered.model_copy(update={"text": text})


def tamper_subtotal(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Change a subtotal so it no longer matches the items above it."""
    for line in rendered.text.splitlines():
        if SUBTOTAL.search(line):
            broken = MONEY_IN_LINE.sub("€1", line, count=1)
            return _with_text(facts, rendered, rendered.text.replace(line, broken, 1))
    return None


def tamper_total(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Change the total so it no longer matches the subtotals."""
    for line in rendered.text.splitlines():
        if TOTAL.search(line):
            broken = MONEY_IN_LINE.sub("€999,999", line, count=1)
            return _with_text(facts, rendered, rendered.text.replace(line, broken, 1))
    return None


def edit_locked_span(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Reword locked legal language, the way a model paraphrasing would."""
    for span in template.locked_spans():
        if span.text in rendered.text:
            reworded = span.text.replace("The ", "This ", 1) + " (as amended)"
            return _with_text(facts, rendered, rendered.text.replace(span.text, reworded, 1))
    return None


def insert_unknown_statute(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Cite a statute the corpus never contained. The hallucination case."""
    return _with_text(facts, rendered, rendered.text + "\n- Claim also brought under § 823 ZPO.\n")


def delete_exhibit(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Drop a lettered exhibit, leaving the list one item short."""
    lines = rendered.text.splitlines()
    for index, line in enumerate(lines):
        if LETTERED_ITEM.match(line.strip()):
            del lines[index]
            return _with_text(facts, rendered, "\n".join(lines) + "\n")
    return None


def reverse_dates(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Swap two dates the corpus always writes in one order."""
    sequence = _date_sequence(template)
    pair = [name for name in sequence if facts.get(name)][:2]
    if len(pair) < 2:
        return None
    first, second = pair
    swapped = facts.model_copy(deep=True)
    swapped.values[first], swapped.values[second] = facts.get(second), facts.get(first)
    return swapped, rendered


def drop_required_value(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Lose a value the template requires, as an incomplete intake would."""
    required = [name for name in template.required_variables() if name in facts.values]
    if not required:
        return None
    thinned = facts.model_copy(deep=True)
    thinned.values.pop(required[0])
    return thinned, rendered


def break_derivation(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Set a derived amount to a figure its formula does not produce."""
    targets = [
        invariant.params.get("target", "")
        for invariant in template.invariants
        if invariant.check == "derivation"
    ]
    target = next((name for name in targets if facts.get(name)), None)
    if target is None:
        return None
    wrong = facts.model_copy(deep=True)
    wrong.values[target] = "€1,000"
    return wrong, rendered


def repeat_a_passage(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> Corrupted:
    """Restate one drafted line in another drafted span, as a weak model does.

    A line is overwritten rather than inserted so the line count stays put and the
    provenance the check reads stays true.
    """
    lines = rendered.text.splitlines()
    candidates = [
        (number, entry.element_id)
        for entry in rendered.provenance
        if entry.kind == "generated"
        for number in range(entry.start_line, entry.end_line + 1)
        if 0 < number <= len(lines) and sentences(lines[number - 1])
    ]
    source = candidates[0] if candidates else None
    target = next((item for item in candidates if item[1] != source[1]), None) if source else None
    if source is None or target is None:
        return None

    lines[target[0] - 1] = lines[source[0] - 1]
    return _with_text(facts, rendered, "\n".join(lines) + "\n")


def _date_sequence(template: Template) -> list[str]:
    for invariant in template.invariants:
        if invariant.check == "date_order":
            return [name for name in invariant.params.get("sequence", "").split(",") if name]
    return []


SUITE: list[Corruption] = [
    Corruption("subtotal_tampered", "money_subtotals", "A subtotal no longer sums its items.", tamper_subtotal),
    Corruption("total_tampered", "money_subtotals", "The total no longer sums the subtotals.", tamper_total),
    Corruption("locked_span_reworded", "locked_spans", "Locked legal language paraphrased.", edit_locked_span),
    Corruption("unknown_statute", "statute_whitelist", "A statute outside the corpus.", insert_unknown_statute),
    Corruption("exhibit_deleted", "item_count", "The exhibit list is one item short.", delete_exhibit),
    Corruption("dates_reversed", "date_order", "Two case dates in the wrong order.", reverse_dates),
    Corruption("required_value_missing", "required_slots", "A required intake value is absent.", drop_required_value),
    Corruption("derivation_broken", "derivation", "A derived amount contradicts its formula.", break_derivation),
    Corruption(
        "passage_repeated",
        "no_repeated_content",
        "One drafted passage restates another.",
        repeat_a_passage,
    ),
]
