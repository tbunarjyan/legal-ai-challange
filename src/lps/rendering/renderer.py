"""Template + case facts + drafted spans -> a document.

The renderer owns all fixed text. Drafted prose is only ever inserted into the
slots reserved for it, which is what makes "the model cannot alter locked legal
language" a structural guarantee rather than a prompt instruction.
"""

from __future__ import annotations

import re

from lps.schemas import (
    CaseFacts,
    DraftedSpan,
    FixedSpan,
    GeneratedSpan,
    RenderedDoc,
    SectionSpec,
    SlotLine,
    Template,
)
from lps.rendering.conditions import evaluate_condition
from lps.rendering.ledger import Ledger
from lps.rendering.writer import Writer

ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
DEGRADED_MARKER = "[DRAFTING FAILED — attorney to complete this section]"
PLACEHOLDER = re.compile(r"\{([^}]+)\}")


def render(
    template: Template,
    facts: CaseFacts,
    drafts: dict[str, DraftedSpan] | None = None,
    *,
    excluded_sections: set[str] | None = None,
    excluded_blocks: set[str] | None = None,
    included_optional: set[str] | None = None,
) -> RenderedDoc:
    """Write the document.

    `included_optional` switches on the minority clauses the template keeps but
    leaves out by default, and `excluded_blocks` drops individual elements. Both
    are the lawyer's decision to make, not the system's.
    """
    drafts = drafts or {}
    excluded = excluded_sections or set()
    dropped = excluded_blocks or set()
    optional = included_optional or set()
    writer = Writer()
    ledger = Ledger()

    _render_header(writer, template, facts)

    roman_index = 0
    for section in template.sections:
        if section.section_id in excluded or not evaluate_condition(section.condition, facts):
            continue

        title = section.canonical_title
        if section.numbering == "roman":
            numeral = ROMAN[roman_index] if roman_index < len(ROMAN) else str(roman_index + 1)
            title = f"{numeral}. {title}"
            roman_index += 1

        writer.place([f"{'#' * section.level} {title}"])
        ledger.reset()

        for block in section.content:
            if block.element_id in dropped:
                continue
            if getattr(block, "presence", "required") == "optional" and block.element_id not in optional:
                continue
            _render_block(writer, ledger, block, section, template, facts, drafts)

    return writer.finish()


def _render_header(writer: Writer, template: Template, facts: CaseFacts) -> None:
    writer.place([f"# {template.style.document_title}"])

    fields = [
        f"**{template.style.labels.get(field, field)}:** {facts.get(field)}  "
        for field in template.style.header_fields
        if facts.get(field)
    ]
    if fields:
        start = writer.place(fields)
        writer.attribute("header", "header", "header", start)


def _render_block(
    writer: Writer,
    ledger: Ledger,
    block,
    section: SectionSpec,
    template: Template,
    facts: CaseFacts,
    drafts: dict[str, DraftedSpan],
) -> None:
    lines = _block_lines(writer, ledger, block, template, facts, drafts)
    if not lines:
        return

    start = writer.place(lines)
    ledger.observe(lines)
    writer.attribute(block.element_id, section.section_id, block.kind, start)


def _block_lines(
    writer: Writer,
    ledger: Ledger,
    block,
    template: Template,
    facts: CaseFacts,
    drafts: dict[str, DraftedSpan],
) -> list[str]:
    """The lines a block contributes, or none when it does not apply."""
    if isinstance(block, FixedSpan):
        return [block.text] if evaluate_condition(block.condition, facts) else []

    if isinstance(block, SlotLine):
        line = _render_slot(writer, ledger, block, template, facts)
        return [] if line is None else [line]

    if isinstance(block, GeneratedSpan):
        drafted = drafts.get(block.element_id)
        if drafted is None:
            # A missing draft is a failure and says so. An empty one is the
            # drafter reporting that this gap has nothing to add for this case.
            writer.degraded.append(block.element_id)
            return [DEGRADED_MARKER]
        return drafted.text.strip().splitlines()

    return []


def _render_slot(
    writer: Writer, ledger: Ledger, block: SlotLine, template: Template, facts: CaseFacts
) -> str | None:
    """A slot line, or None when the line has nothing to say.

    Computed amounts are derived rather than taken from intake, but only when every
    variable in the line is marked computed on the template. If a lawyer supplies
    the figure anywhere else in the document it stays an intake value, and the
    arithmetic validator does the checking instead of the renderer.

    A line whose every value is missing is dropped: an optional clause with no
    facts behind it is not part of this case, and emitting it with the placeholders
    showing would only trip the required_slots check.
    """
    if _is_computed(block, template):
        value = ledger.value_for(block.computes or "subtotal")
        for name in block.variables:
            writer.computed[name] = value
        return PLACEHOLDER.sub(lambda match: value, block.pattern)

    known = writer.computed
    if block.variables and not any(facts.get(name) or known.get(name) for name in block.variables):
        return None

    return substitute(block.pattern, facts, known)


def _is_computed(block: SlotLine, template: Template) -> bool:
    if not block.computes or not block.variables:
        return False
    specs = [template.variables.get(name) for name in block.variables]
    return all(spec is not None and spec.computed for spec in specs)


def substitute(pattern: str, facts: CaseFacts, computed: dict[str, str] | None = None) -> str:
    """Fill a slot pattern. Unknown values are left visible, not silently blanked.

    `computed` holds the figures the document has already derived about itself, so a
    total restated further down reuses the arithmetic rather than a second typed
    number that could disagree with it.

    A leftover `{placeholder}` is caught by the required_slots check, so a missing
    value fails loudly instead of producing a plausible-looking gap.
    """
    computed = computed or {}

    def replace(match: re.Match) -> str:
        name = match.group(1)
        return facts.get(name) or computed.get(name) or match.group(0)

    return PLACEHOLDER.sub(replace, pattern)
