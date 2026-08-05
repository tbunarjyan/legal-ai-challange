"""Title and key normalisation shared by the parser and the induction layer."""

from __future__ import annotations

import re

ORDINAL_PREFIX = re.compile(r"^(?:[IVXLC]+|\d+)\s*[.)]\s*")


def snake(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def normalise_key(title: str) -> str:
    """Section key used to align the same section across documents.

    Strips the ordinal so "III. RELIEF SOUGHT" and "IV. RELIEF SOUGHT" align:
    the two document types number that section differently.
    """
    cleaned = title.strip().rstrip(":").strip()
    cleaned = ORDINAL_PREFIX.sub("", cleaned)
    return snake(cleaned)


def strip_ordinal(title: str) -> str:
    """The heading as the firm writes it, minus the ordinal.

    A trailing colon is kept, unlike in the key: "Documents Attached:" and
    "Documents Attached" align to the same section, but the colon is part of the
    heading and reappears in the rendered document.
    """
    return ORDINAL_PREFIX.sub("", title.strip())


def has_ordinal(title: str) -> bool:
    return bool(ORDINAL_PREFIX.match(title.strip()))
