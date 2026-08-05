"""Arithmetic the documents assert about themselves."""

from __future__ import annotations

from lps.settings import setting
from lps.validation.registry import CheckContext, register
from lps.validation.values import SUBTOTAL, TOTAL, evaluate_arithmetic, parse_money

TOLERANCE: float = float(setting("validation.money_tolerance"))


@register("money_subtotals")
def money_subtotals(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """Itemised amounts must sum to their subtotal, and subtotals to the total."""
    running: list[float] = []
    subtotals: list[float] = []
    problems: list[str] = []

    for line in ctx.rendered.text.splitlines():
        if line.startswith("#"):
            # Items belong to the section that states them. An amount in the
            # factual background is not a damages item, so a heading closes the run.
            running = []
            continue

        subtotal_match = SUBTOTAL.search(line)
        total_match = TOTAL.search(line)

        if subtotal_match:
            declared = parse_money(subtotal_match.group(0)) or 0.0
            actual = sum(running)
            if abs(declared - actual) > TOLERANCE:
                problems.append(f"subtotal €{declared:,.0f} does not match its items (€{actual:,.0f})")
            subtotals.append(declared)
            running = []
            continue

        if total_match:
            declared = parse_money(total_match.group(0)) or 0.0
            actual = sum(subtotals)
            if abs(declared - actual) > TOLERANCE:
                problems.append(f"total €{declared:,.0f} does not match the subtotals (€{actual:,.0f})")
            continue

        if line.strip().startswith("-"):
            value = parse_money(line)
            if value is not None:
                running.append(value)

    if not subtotals:
        return True, "No itemised amounts in this document."
    if problems:
        return False, "; ".join(problems)
    return True, f"{len(subtotals)} subtotal(s) and the total add up."


@register("derivation")
def derivation(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """A value the corpus computes from another, e.g. severance = 6 * salary.

    Reported as a warning by default: the corpus itself contains a principled
    exception, so a deviation is worth surfacing, not blocking.
    """
    target = params.get("target", "")
    expression = params.get("expr", "")
    actual = parse_money(ctx.facts.get(target, ""))
    expected = evaluate_arithmetic(expression, ctx.facts)
    if actual is None or expected is None:
        return True, f"Cannot check {target} = {expression} with the supplied facts."
    if abs(actual - expected) > TOLERANCE:
        return False, f"{target} is €{actual:,.0f}, but {expression} gives €{expected:,.0f}"
    return True, f"{target} matches {expression}."
