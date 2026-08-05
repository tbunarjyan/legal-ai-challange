"""Matching a line of a real document against a template.

Used twice: at learn time to say how much of the corpus the template accounts
for, and at evaluation time to ask the same question about a document the
template was not learned from. Both need the same rule, so it lives here once.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from lps.schemas import FixedSpan, SlotLine, Template

PLACEHOLDER = re.compile(r"\\\{([^}]+)\\\}")  # a placeholder inside an escaped pattern


@dataclass
class LineMatch:
    kind: str  # "fixed" | "slot" | "none"
    element_id: str = ""
    values: dict[str, str] = field(default_factory=dict)

    @property
    def matched(self) -> bool:
        return self.kind != "none"


class LineMatcher:
    """Template lines, compiled once, ready to be matched against document text."""

    def __init__(self, template: Template) -> None:
        self.fixed: dict[str, str] = {}
        self.slots: list[tuple[re.Pattern[str], SlotLine, list[str]]] = []

        for _, block in template.blocks():
            if isinstance(block, FixedSpan):
                self.fixed.setdefault(block.text.strip(), block.element_id)
                for variant in block.variants:
                    self.fixed.setdefault(variant.strip(), block.element_id)
            elif isinstance(block, SlotLine):
                for pattern in [block.pattern, *block.variants]:
                    regex, names = compile_pattern(pattern)
                    self.slots.append((regex, block, names))

    def match(self, line: str) -> LineMatch:
        text = line.strip()
        if text in self.fixed:
            return LineMatch("fixed", self.fixed[text])

        for regex, block, names in self.slots:
            found = regex.match(text)
            if found:
                values = {name: found.group(f"g{index}").strip() for index, name in enumerate(names)}
                return LineMatch("slot", block.element_id, values)

        return LineMatch("none")


def compile_pattern(pattern: str) -> tuple[re.Pattern[str], list[str]]:
    """A slot pattern as a regex with one capture group per placeholder.

    Values are captured rather than skipped so the same code can answer "does this
    line match?" and "what value did this document put here?".
    """
    names: list[str] = []

    def capture(match: re.Match) -> str:
        names.append(match.group(1))
        return f"(?P<g{len(names) - 1}>.+?)"

    body = PLACEHOLDER.sub(capture, re.escape(pattern))
    return re.compile(f"^{body}$"), names
