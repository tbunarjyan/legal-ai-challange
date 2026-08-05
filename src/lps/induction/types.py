"""What the deterministic induction layer accumulates.

These are dataclasses rather than Pydantic models on purpose: they never cross a
process or model boundary, they only carry evidence between the induction steps
and the template builder.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from lps.schemas import Example, ListShape, SourceRef

PLACEHOLDER = re.compile(r"\{([^}]+)\}")


@dataclass
class VariableCandidate:
    """One detected value, before the synthesiser has named it."""

    induced_name: str
    type_hint: str
    context: str = ""
    examples: list[Example] = field(default_factory=list)
    # Every sentence the value was observed in. One entry until coreference decides
    # that several candidates are this one value; a synthesiser that can see all of
    # them names the field better than one shown a single sentence.
    contexts: list[str] = field(default_factory=list)
    # The induced names folded into this one, kept so a merge can be explained.
    merged_from: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.contexts and self.context:
            self.contexts = [self.context]


@dataclass
class LineGroup:
    """One line pattern, as observed across the batch."""

    masked: str
    position: float
    index: int = 0  # position within its section, assigned once the groups are ordered
    raw_by_doc: dict[str, str] = field(default_factory=dict)
    values_by_doc: dict[str, dict[str, str]] = field(default_factory=dict)
    sources: list[SourceRef] = field(default_factory=list)
    # Masked forms folded into this group, minus the one that won. Kept because the
    # winner is only the most frequent phrasing, not the only valid one, and reading
    # an unseen filing means recognising the others too.
    alternates: list[str] = field(default_factory=list)

    @property
    def support(self) -> int:
        return len(self.raw_by_doc)

    @property
    def placeholders(self) -> list[str]:
        return sorted(set(PLACEHOLDER.findall(self.masked)))

    def dominant_raw(self) -> str:
        return Counter(self.raw_by_doc.values()).most_common(1)[0][0]

    def variants(self) -> list[str]:
        return [text for text, _ in Counter(self.raw_by_doc.values()).most_common()]


@dataclass
class SectionCluster:
    """The same section, gathered from every document that has it."""

    section_id: str
    canonical_title: str
    titles: Counter = field(default_factory=Counter)
    role: str = "other"
    level: int = 2
    numbering: str = "none"
    doc_ids: set[str] = field(default_factory=set)
    position: float = 0.0
    groups: list[LineGroup] = field(default_factory=list)


@dataclass
class Induction:
    """Everything the deterministic layer learned about one document type."""

    doc_type: str
    doc_ids: list[str]
    clusters: list[SectionCluster]
    variables: dict[str, VariableCandidate]
    known_statutes: list[str]
    # An induced name that was folded into another candidate -> the candidate that
    # absorbed it. The template builder resolves placeholders through this, because
    # the line still carries the name whose candidate is gone.
    aliases: dict[str, str] = field(default_factory=dict)
    # Lines the annotator read as formulaic legal language that must not be
    # reworded. A second opinion on protection, taken from the documents rather
    # than from the synthesiser's view of the induction.
    protected_lines: set[str] = field(default_factory=set)
    document_title: str = ""
    header_fields: list[str] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)
    list_shapes: list[ListShape] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.doc_ids)
