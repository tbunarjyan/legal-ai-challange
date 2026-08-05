"""Markdown document -> ParsedDoc. No model calls.

Scope, stated honestly: this parser expects markdown headings and bold key-value
blocks, and fails loudly rather than guessing at anything else. A PDF does not
arrive here directly - `lps.ingestion` transcribes it into this shape with a
vision model first, which is exactly what this narrow contract makes possible.
"""

from __future__ import annotations

import re

from lps.schemas import DocLine, ParsedDoc, Section
from lps.parsing.text import normalise_key, snake

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
KEY_VALUE = re.compile(r"^\*\*(?P<key>[^*]+?):\*\*\s*(?P<value>.*?)\s*$")
SEPARATOR = re.compile(r"^-{3,}$")

PARTY_SECTIONS = ("plaintiff", "defendant")


class ParseError(RuntimeError):
    pass


def parse_markdown(text: str, doc_id: str, doc_type: str, path: str = "") -> ParsedDoc:
    lines = text.splitlines()
    title = ""
    sections: list[Section] = []
    metadata: dict[str, str] = {}
    labels: dict[str, str] = {}
    current: Section | None = None
    order = 0

    for index, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        heading = HEADING.match(line)

        if heading:
            level = len(heading.group(1))
            heading_text = heading.group(2).strip()
            if level == 1 and not title:
                title = heading_text
                continue
            current = Section(
                title=heading_text,
                key=normalise_key(heading_text),
                level=level,
                order_index=order,
                start_line=index,
            )
            order += 1
            sections.append(current)
            continue

        if not line.strip() or SEPARATOR.match(line.strip()):
            continue

        if current is None:
            # Header block between the H1 and the first section heading.
            match = KEY_VALUE.match(line.strip())
            if match:
                key = snake(match.group("key"))
                metadata[key] = match.group("value").strip()
                labels[key] = match.group("key").strip()
            continue

        current.lines.append(DocLine(number=index, text=line.strip()))

    if not sections:
        raise ParseError(f"{doc_id}: no sections found. This parser needs markdown headings.")

    parties, party_labels = extract_parties(sections)
    labels.update(party_labels)
    return ParsedDoc(
        doc_id=doc_id,
        doc_type=doc_type,
        path=path,
        title=title,
        metadata=metadata,
        parties=parties,
        sections=sections,
        labels=labels,
    )


def extract_parties(sections: list[Section]) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    parties: dict[str, dict[str, str]] = {}
    labels: dict[str, str] = {}
    for section in sections:
        if section.key not in PARTY_SECTIONS:
            continue
        fields: dict[str, str] = {}
        for line in section.lines:
            match = KEY_VALUE.match(line.text)
            if match:
                key = snake(match.group("key"))
                fields[key] = match.group("value").strip()
                labels[f"{section.key}_{key}"] = match.group("key").strip()
        parties[section.key] = fields
    return parties, labels
