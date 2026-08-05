"""Chronology the corpus is consistent about."""

from __future__ import annotations

from datetime import datetime

from lps.validation.registry import CheckContext, register
from lps.validation.values import parse_date


@register("date_order")
def date_order(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """Case dates must run in the expected chronological order."""
    sequence = [name.strip() for name in params.get("sequence", "").split(",") if name.strip()]
    seen: list[tuple[str, datetime]] = []
    for name in sequence:
        raw = ctx.facts.get(name)
        if not raw:
            continue
        parsed = parse_date(raw)
        if parsed is None:
            return False, f"'{name}' is not a date the system can read: {raw!r}"
        seen.append((name, parsed))

    for (earlier_name, earlier), (later_name, later) in zip(seen, seen[1:]):
        if earlier > later:
            return False, f"{earlier_name} ({earlier:%Y-%m-%d}) is after {later_name} ({later:%Y-%m-%d})"
    return True, f"{len(seen)} date(s) in order: {' < '.join(name for name, _ in seen)}"
