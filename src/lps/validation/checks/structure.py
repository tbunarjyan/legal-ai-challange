"""Checks on the shape of the rendered document."""

from __future__ import annotations

import re

from lps.validation.registry import CheckContext, register
from lps.validation.values import LEFTOVER_SLOT


@register("locked_spans")
def locked_spans(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """Locked legal language must survive generation byte for byte.

    Compared line by line rather than as a substring: a qualifier appended to a
    locked clause leaves the original text intact as a substring, and that is
    exactly the kind of edit locking exists to prevent.
    """
    locked = ctx.template.locked_spans()
    lines = {line.strip() for line in ctx.rendered.text.splitlines()}
    missing = [span.element_id for span in locked if span.text.strip() not in lines]
    if missing:
        return False, f"Locked text altered or missing: {', '.join(missing)}"
    return True, f"All {len(locked)} locked span(s) preserved."


@register("required_slots")
def required_slots(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """Every required variable supplied, and nothing left unsubstituted."""
    missing = [name for name in ctx.template.required_variables() if not ctx.facts.get(name)]
    leftover = sorted(set(LEFTOVER_SLOT.findall(ctx.rendered.text)))
    problems = []
    if missing:
        problems.append(f"missing values: {', '.join(missing)}")
    if leftover:
        problems.append(f"unsubstituted placeholders: {', '.join(leftover)}")
    if problems:
        return False, "; ".join(problems)
    return True, "All required values present and substituted."


@register("item_count")
def item_count(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """A list the firm consistently writes at a fixed length, in one section."""
    pattern = re.compile(params.get("pattern", "^$"))
    expected = int(params.get("expected", "0"))
    section = params.get("section", "")
    lines = ctx.rendered.lines_of(section) if section else ctx.rendered.text.splitlines()
    actual = sum(1 for line in lines if pattern.match(line.strip()))
    where = f" in {section}" if section else ""
    if actual != expected:
        return False, f"Expected {expected} item(s){where}, found {actual}."
    return True, f"{actual} item(s){where}, as expected."
