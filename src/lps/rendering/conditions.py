"""Evaluating a template condition against the case facts.

Supports `field == "value"`, `field != "value"` and `field in ["a", "b"]`.
No eval(): conditions arrive from learned data and from the review UI, so they get
a fixed grammar instead of arbitrary execution.
"""

from __future__ import annotations

import re

from lps.schemas import CaseFacts

COMPARISON = re.compile(r'\s*(\w+)\s*(==|!=)\s*"([^"]*)"\s*')
MEMBERSHIP = re.compile(r"\s*(\w+)\s+in\s+\[([^\]]*)\]\s*")


def evaluate_condition(expression: str | None, facts: CaseFacts) -> bool:
    if not expression:
        return True

    match = COMPARISON.fullmatch(expression)
    if match:
        field, operator, value = match.groups()
        actual = facts.get(field)
        return actual == value if operator == "==" else actual != value

    match = MEMBERSHIP.fullmatch(expression)
    if match:
        field, raw_values = match.groups()
        options = [item.strip().strip('"') for item in raw_values.split(",") if item.strip()]
        return facts.get(field) in options

    raise ValueError(f"Unsupported condition: {expression!r}")
