"""Collecting output lines and recording which element produced each one.

Every emitted line is attributed to the template element responsible, which is
what makes "why did this clause appear?" answerable mechanically, and what the
feedback loop uses to attribute a lawyer's edits.

The writer also owns vertical spacing, because spacing is not the business of the
elements: whether a blank line belongs between two blocks depends on what the
previous block ended with, which only the writer knows.
"""

from __future__ import annotations

import re

from lps.schemas import ProvenanceEntry, RenderedDoc

BULLET = re.compile(r"^[-*]\s")
NUMBERED = re.compile(r"^\d+\.\s")
FIELD = re.compile(r"^\*\*[^*]+:\*\*")  # "**Employee ID:** EMP-2019-0847"
LINE_BREAK = "  "  # markdown hard line break, as the source documents use


class Writer:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.provenance: list[ProvenanceEntry] = []
        self.degraded: list[str] = []
        self.computed: dict[str, str] = {}

    def emit(self, text: str = "") -> None:
        """Append a line exactly as given, spacing included."""
        self.lines.append(text)

    def place(self, lines: list[str]) -> int:
        """Append a block, spaced from what precedes it. Returns its first line."""
        if self.lines and self._needs_blank(self.lines[-1], lines[0]):
            self.lines.append("")
        start = len(self.lines) + 1
        self.lines.extend(lines)
        return start

    @staticmethod
    def _needs_blank(previous: str, next_line: str) -> bool:
        """A line continuing a list or a field block stays with it.

        The firm's filings run bullets directly under the heading or numbered item
        they belong to, keep the party fields on consecutive lines, and separate
        everything else by a blank line.
        """
        if FIELD.match(next_line) and FIELD.match(previous):
            return False
        if not BULLET.match(next_line):
            return True
        return not (
            BULLET.match(previous) or NUMBERED.match(previous) or previous.startswith("#")
        )

    def attribute(self, element_id: str, section_id: str, kind: str, start_line: int) -> None:
        self.provenance.append(
            ProvenanceEntry(
                element_id=element_id,
                section_id=section_id,
                kind=kind,
                start_line=start_line,
                end_line=len(self.lines),
            )
        )

    def finish(self) -> RenderedDoc:
        return RenderedDoc(
            text="\n".join(self._hard_breaks()).rstrip() + "\n",
            provenance=self.provenance,
            degraded=self.degraded,
            computed=self.computed,
        )

    def _hard_breaks(self) -> list[str]:
        """Field lines that run together need markdown's hard line break.

        Done at the end rather than per line so that no line is added or removed,
        which keeps the provenance line numbers valid.
        """
        lines = list(self.lines)
        for index, line in enumerate(lines[:-1]):
            if FIELD.match(line) and FIELD.match(lines[index + 1]) and not line.endswith(LINE_BREAK):
                lines[index] = line + LINE_BREAK
        return lines
