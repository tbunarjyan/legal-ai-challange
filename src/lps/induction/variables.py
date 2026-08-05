"""Turning masked placeholders into named variable candidates.

This layer stops at "a date appears here, in this sentence, with these observed
values". Deciding that it means `hire_date` is a language judgement, so it is
left to the synthesiser agent; that is what keeps this code general instead of
hard-coded to the sample corpus.
"""

from __future__ import annotations

import re

from lps.schemas import Example, ParsedDoc
from lps.induction.thresholds import MIN_SHARED_SUPPORT
from lps.induction.types import SectionCluster, VariableCandidate

# Marks the value being named inside its sentence, so the synthesiser sees which
# position it is naming rather than only the sentence it belongs to.
TARGET_MARKER = "<<HERE>>"

POSITIONAL_NAME = re.compile(r"(?:date|money)_\d+")


def induced_name(section_id: str, group_index: int, placeholder: str) -> str:
    """Scope a positionally detected placeholder to the exact line it came from.

    "date_1" in two different sentences may or may not mean the same thing.
    Keeping them distinct here lets the synthesiser decide, and lets several of
    them map onto one meaningful name when they genuinely are the same value.
    """
    if POSITIONAL_NAME.fullmatch(placeholder):
        return f"{section_id}_{group_index:02d}__{placeholder}"
    return placeholder


def type_hint(name: str) -> str:
    stem = name.split("__")[-1]
    if stem.startswith("date") or stem.endswith("date"):
        return "date"
    if stem.startswith("money") or any(word in stem for word in ("salary", "amount", "value", "damages")):
        return "money"
    if "address" in stem:
        return "address"
    if "court" in stem:
        return "court"
    if stem.endswith("_id") or stem in ("case_no", "registration", "employee_id"):
        return "id"
    if "company" in stem:
        return "company"
    if "name" in stem or "representative" in stem or "contact" in stem:
        return "person"
    return "text"


def collect_variables(
    clusters: list[SectionCluster], docs: list[ParsedDoc]
) -> dict[str, VariableCandidate]:
    """One candidate per placeholder, with the context the synthesiser names it from."""
    candidates: dict[str, VariableCandidate] = {}

    for cluster in clusters:
        for group in cluster.groups:
            if group.support < MIN_SHARED_SUPPORT:
                continue
            for placeholder in group.placeholders:
                induced = induced_name(cluster.section_id, group.index, placeholder)
                candidate = candidates.setdefault(
                    induced,
                    VariableCandidate(
                        induced_name=induced,
                        type_hint=type_hint(placeholder),
                        context=group.masked.replace("{%s}" % placeholder, TARGET_MARKER),
                    ),
                )
                for doc_id, values in group.values_by_doc.items():
                    if placeholder in values:
                        candidate.examples.append(Example(doc_id=doc_id, value=values[placeholder]))

    # Party and metadata fields are already meaningfully named, so they are added
    # even when they only appear in the header block.
    for doc in docs:
        for name, value in doc.entity_values().items():
            if not value:
                continue
            candidate = candidates.setdefault(
                name,
                VariableCandidate(
                    induced_name=name, type_hint=type_hint(name), context=f"header field {name}"
                ),
            )
            candidate.examples.append(Example(doc_id=doc.doc_id, value=value))

    return candidates
