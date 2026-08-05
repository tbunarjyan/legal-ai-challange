"""Replacing case-specific values with placeholders.

Masking is what lets two sentences that differ only in a name, a date or an
amount collapse onto one pattern. Statutes are deliberately never masked: fixed
legal language must stay literal so it can be locked and byte-checked later.
"""

from __future__ import annotations

import re

from lps.legal import ACT_ACRONYM, STATUTE
from lps.schemas import ParsedDoc
from lps.settings import setting

# Must end on a digit: "€6,500." is an amount followed by a full stop, and
# swallowing the stop into the placeholder loses it from the pattern.
MONEY = re.compile(r"€\s?\d(?:[\d.,]*\d)?")
DATE = re.compile(r"\b[A-Z][a-z]+ \d{1,2}, \d{4}\b")

# Party and metadata fields worth masking. Values such as "Employee ID" are
# masked too because they are case-specific, but free-text fields are not.
MASKED_PARTY_FIELDS: set[str] = set(setting("induction.masked_party_fields"))

__all__ = ["ACT_ACRONYM", "STATUTE", "build_mask_map", "collect_statutes", "mask_line"]


def build_mask_map(doc: ParsedDoc) -> list[tuple[str, str]]:
    """Literal values worth replacing in this document, longest first.

    Longest first matters: "Maria Schmidt" must be replaced before "Maria".
    """
    pairs: list[tuple[str, str]] = []
    for party, fields in doc.parties.items():
        for field_name, value in fields.items():
            if field_name in MASKED_PARTY_FIELDS and len(value) > 2:
                pairs.append((value, f"{party}_{field_name}"))
    for key, value in doc.metadata.items():
        if len(value) > 2:
            pairs.append((value, key))
    return sorted(pairs, key=lambda pair: len(pair[0]), reverse=True)


def mask_line(text: str, mask_map: list[tuple[str, str]]) -> tuple[str, dict[str, str]]:
    """Replace case-specific values with placeholders.

    Returns the masked line and the literal values that were taken out of it, so
    the same line in another document can be compared pattern to pattern while
    its values are kept as examples.
    """
    masked = text
    values: dict[str, str] = {}

    for value, name in mask_map:
        if value and value in masked:
            masked = masked.replace(value, "{%s}" % name)
            values[name] = value

    masked, protected = _protect_statutes(masked)

    for pattern, type_hint in ((DATE, "date"), (MONEY, "money")):
        counter = 0
        while True:
            match = pattern.search(masked)
            if not match:
                break
            counter += 1
            name = f"{type_hint}_{counter}"
            values[name] = match.group(0).strip()
            masked = masked[: match.start()] + "{%s}" % name + masked[match.end() :]

    masked = _restore(masked, protected)
    return re.sub(r"\s+", " ", masked).strip(), values


def _protect_statutes(text: str) -> tuple[str, list[str]]:
    """Hide statutory references from the date and money maskers."""
    protected: list[str] = []

    def protect(match: re.Match) -> str:
        protected.append(match.group(0))
        return "\x00%d\x00" % (len(protected) - 1)

    return STATUTE.sub(protect, text), protected


def _restore(text: str, protected: list[str]) -> str:
    for index, original in enumerate(protected):
        text = text.replace("\x00%d\x00" % index, original)
    return text


def collect_statutes(docs: list[ParsedDoc]) -> list[str]:
    """Every statutory reference the corpus contains. The citation whitelist."""
    found: set[str] = set()
    for doc in docs:
        for section in doc.sections:
            for line in section.lines:
                found.update(match.strip() for match in STATUTE.findall(line.text))
                found.update(ACT_ACRONYM.findall(line.text))
    return sorted(found)
