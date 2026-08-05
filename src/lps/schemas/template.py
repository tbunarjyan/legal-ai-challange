"""The template: what the system learns and stores. The central artifact."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

VariableType = Literal["person", "company", "address", "date", "money", "statute", "court", "id", "text"]


class Support(BaseModel):
    """How many source documents back an element."""

    count: int
    total: int

    @property
    def ratio(self) -> float:
        return self.count / self.total if self.total else 0.0

    def __str__(self) -> str:
        return f"{self.count}/{self.total}"


class SourceRef(BaseModel):
    doc_id: str
    start_line: int
    end_line: int
    text: str = ""


class Example(BaseModel):
    doc_id: str
    value: str


class VariableSpec(BaseModel):
    name: str
    type: VariableType
    required: bool = True
    examples: list[Example] = Field(default_factory=list)
    # An arithmetic suggestion such as "6 * monthly_salary". Never auto-applied
    # silently: the intake form pre-fills it and the lawyer can override.
    derivation: str | None = None
    # True when the value is computed from other content at render time, so the
    # intake form must not ask a lawyer to type it.
    computed: bool = False
    # The name the synthesiser wanted for this value, when a source document had
    # already given that name a different value. The merge was refused and this
    # value kept its own field, because one intake value cannot fill two sentences
    # that the corpus fills differently.
    split_from: str | None = None
    note: str | None = None


class FixedSpan(BaseModel):
    """Text reproduced from the source documents.

    protection="locked"    -> no generation step may alter it, byte-equality is
                              asserted after rendering.
    protection="preferred" -> rendered by default, a human may drop it, because
                              the corpus itself sometimes drops it.
    """

    kind: Literal["fixed"] = "fixed"
    element_id: str
    text: str
    protection: Literal["locked", "preferred"] = "preferred"
    # "optional" means a minority of the corpus wrote it, so it is kept as
    # evidence of variation but left out of the default document.
    presence: Literal["required", "optional"] = "required"
    support: Support
    sources: list[SourceRef] = Field(default_factory=list)
    # Alternative wordings observed in the corpus. When a span has variants that
    # split the batch, needs_review is set and the template review screen asks a
    # human to pick the canonical form or attach a condition.
    variants: list[str] = Field(default_factory=list)
    condition: str | None = None
    needs_review: bool = False
    # Set when a named human settled the wording during template review, so the
    # choice is attributable rather than just "the flag went away".
    chosen_by: str | None = None


class SlotLine(BaseModel):
    """A sentence that is identical across documents apart from typed values."""

    kind: Literal["slot_line"] = "slot_line"
    element_id: str
    pattern: str  # "... as {position} from {hire_date}, until ..."
    variables: list[str] = Field(default_factory=list)
    # The other ways the corpus phrases this same line. One clause, several
    # wordings: "Award back pay from {x}" and "Payment of salary and benefits from
    # {x}" are the same request. The renderer writes `pattern`; matching an existing
    # filing has to accept any of these, or a document that used a minority phrasing
    # reads as though it were missing the clause entirely.
    variants: list[str] = Field(default_factory=list)
    presence: Literal["required", "optional"] = "required"
    support: Support
    sources: list[SourceRef] = Field(default_factory=list)
    # Set when the line states arithmetic over the lines above it. The renderer
    # computes the value instead of the intake form asking a lawyer to type a
    # figure the document already implies.
    computes: Literal["subtotal", "total"] | None = None


class GeneratedSpan(BaseModel):
    """Prose the drafter writes. The only place a model may produce new text."""

    kind: Literal["generated"] = "generated"
    element_id: str
    instruction: str
    required_inputs: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    style_exemplars: list[SourceRef] = Field(default_factory=list)
    support: Support


Block = Annotated[Union[FixedSpan, SlotLine, GeneratedSpan], Field(discriminator="kind")]


class TitleVariant(BaseModel):
    text: str
    support: Support


class SectionSpec(BaseModel):
    section_id: str
    canonical_title: str
    title_variants: list[TitleVariant] = Field(default_factory=list)
    presence: Literal["required", "optional", "conditional"]
    condition: str | None = None  # evaluated against case facts, e.g. 'subject == "goods"'
    support: Support
    order_index: int
    level: int = 2
    numbering: Literal["roman", "none"] = "none"
    # True when support is partial and a human must confirm whether the section
    # belongs in the firm's standard document.
    needs_review: bool = False
    content: list[Block] = Field(default_factory=list)


class Invariant(BaseModel):
    """A deterministic check, referenced by name so it is always executable."""

    id: str
    check: str  # key in lps.validation.CHECKS
    params: dict[str, str] = Field(default_factory=dict)
    severity: Literal["blocker", "warning"]
    description: str
    support: Support | None = None


class ListShape(BaseModel):
    """A list the firm writes at a consistent length, and where it lives.

    The section matters: the exhibit pattern also matches numbered headings
    elsewhere in the document, so a count over the whole text counts the wrong
    lines.
    """

    id: str
    section_id: str
    pattern: str
    count: int


class StyleProfile(BaseModel):
    """The measurable part of "the firm's style"."""

    document_title: str = ""
    header_fields: list[str] = Field(default_factory=list)  # ordered header block keys
    labels: dict[str, str] = Field(default_factory=dict)  # field name -> label as written
    section_order: list[str] = Field(default_factory=list)
    list_shapes: list[ListShape] = Field(default_factory=list)
    relief_group_titles: list[str] = Field(default_factory=list)
    known_statutes: list[str] = Field(default_factory=list)


class Template(BaseModel):
    template_id: str
    doc_type: str
    version: int
    status: Literal["draft", "active"] = "draft"
    parent_version: int | None = None
    learned_from: list[str] = Field(default_factory=list)
    created_at: str = ""
    approved_by: str | None = None
    variables: dict[str, VariableSpec] = Field(default_factory=dict)
    sections: list[SectionSpec] = Field(default_factory=list)
    invariants: list[Invariant] = Field(default_factory=list)
    style: StyleProfile = Field(default_factory=StyleProfile)

    def blocks(self):
        for section in self.sections:
            for block in section.content:
                yield section, block

    def optional_blocks(self) -> list[tuple[str, str]]:
        """(element_id, text) for the clauses a lawyer can switch on."""
        return [
            (block.element_id, getattr(block, "text", None) or getattr(block, "pattern", ""))
            for _, block in self.blocks()
            if getattr(block, "presence", "required") == "optional"
        ]

    def generated_spans(self) -> list[GeneratedSpan]:
        return [b for _, b in self.blocks() if isinstance(b, GeneratedSpan)]

    def span_context(self, element_id: str) -> dict[str, str | int]:
        """What surrounds a generated span in the document being written.

        A section is usually several gaps separated by shared lines, and a drafter
        that cannot see the lines on either side of its gap has no way to avoid
        repeating what the gap before it already said.
        """
        for section in self.sections:
            ids = [block.element_id for block in section.content]
            if element_id not in ids:
                continue
            index = ids.index(element_id)
            gaps = [b.element_id for b in section.content if isinstance(b, GeneratedSpan)]
            return {
                "section_title": section.canonical_title,
                "preceding_line": _literal(section.content[:index], reverse=True),
                "following_line": _literal(section.content[index + 1 :]),
                "gap_index": gaps.index(element_id),
                "gap_count": len(gaps),
            }
        return {}

    def locked_spans(self) -> list[FixedSpan]:
        return [b for _, b in self.blocks() if isinstance(b, FixedSpan) and b.protection == "locked"]

    def required_variables(self) -> list[str]:
        """Variables a lawyer must supply: required, and not computed at render time."""
        return sorted(
            name for name, spec in self.variables.items() if spec.required and not spec.computed
        )

    def computed_variables(self) -> list[str]:
        return sorted(name for name, spec in self.variables.items() if spec.computed)


def _literal(blocks: list[Block], reverse: bool = False) -> str:
    """The nearest line the template states itself, skipping other gaps."""
    for block in reversed(blocks) if reverse else blocks:
        text = getattr(block, "text", None) or getattr(block, "pattern", None)
        if text:
            return text
    return ""
