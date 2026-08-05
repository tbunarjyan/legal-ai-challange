"""Deterministic document parsing: markdown in, ParsedDoc out."""

from __future__ import annotations

from lps.parsing.corpus import infer_doc_type, load_corpus, load_doc_type, load_flat, parse_file
from lps.parsing.markdown import KEY_VALUE, ParseError, parse_markdown
from lps.parsing.text import has_ordinal, normalise_key, snake, strip_ordinal

__all__ = [
    "KEY_VALUE",
    "ParseError",
    "has_ordinal",
    "infer_doc_type",
    "load_corpus",
    "load_doc_type",
    "load_flat",
    "normalise_key",
    "parse_file",
    "parse_markdown",
    "snake",
    "strip_ordinal",
]
