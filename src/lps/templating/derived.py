"""Values the document computes about itself.

An itemised damages section states its own arithmetic: three item lines, then a
subtotal, then a total over the subtotals. Induction correctly finds those
subtotal lines shared across the corpus, but treating their amounts as intake
fields would ask a lawyer to type figures the document already implies, and to
keep them consistent by hand.

So they are marked here as computed. The renderer derives them from the item
lines above, and `money_subtotals` still verifies the rendered text
independently, reading it back rather than trusting the arithmetic that produced
it.
"""

from __future__ import annotations

import re

from lps.schemas import SlotLine, VariableSpec

SUBTOTAL_LINE = re.compile(r"\*\*Subtotal[^:]*:\s*\{[a-z0-9_]+\}\*\*", re.IGNORECASE)
TOTAL_LINE = re.compile(r"\*\*TOTAL[^:]*:\s*\{[a-z0-9_]+\}\*\*", re.IGNORECASE)


def classify_arithmetic(pattern: str) -> str | None:
    """"subtotal", "total" or None for a slot line's rendered role."""
    if SUBTOTAL_LINE.search(pattern):
        return "subtotal"
    if TOTAL_LINE.search(pattern):
        return "total"
    return None


def mark_computed(sections, variables: dict[str, VariableSpec]) -> list[str]:
    """Flag the variables the document derives for itself. Returns their names.

    A total stated in the damages section is often restated later, in the relief
    sought. That restatement is not intake either: by the time it is rendered the
    figure is already known, and taking it from the same arithmetic is what stops
    the two places disagreeing. So a variable counts as computed when its first
    occurrence is a computed line. A variable used *before* any computed line does
    have to be supplied, and stays on the form.
    """
    first_computed: dict[str, int] = {}
    first_stated: dict[str, int] = {}

    position = 0
    for section in sections:
        for block in section.content:
            position += 1
            if not isinstance(block, SlotLine):
                continue
            seen = first_computed if block.computes else first_stated
            for name in block.variables:
                seen.setdefault(name, position)

    resolved = sorted(
        name
        for name, at in first_computed.items()
        if at < first_stated.get(name, position + 1)
    )
    for name in resolved:
        spec = variables.get(name)
        if spec is None:
            continue
        spec.computed = True
        spec.note = "Computed from the itemised amounts at render time; not an intake field."
    return resolved
