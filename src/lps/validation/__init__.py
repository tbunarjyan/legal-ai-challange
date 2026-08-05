"""Deterministic checks on a generated document.

These properties are all decidable, so no model is involved and none of them may
depend on one. A failing blocker cannot be argued away by any agent: the
validator wins every conflict.

Layout: `values` reads typed data out of text, `registry` holds the name -> check
mapping, `checks/` contains the checks themselves grouped by what they inspect,
and `runner` executes the invariants a template carries.
"""

from __future__ import annotations

from lps.validation import checks  # noqa: F401  (imported for its registration side effect)
from lps.validation.registry import CHECKS, CheckContext, CheckFn, register
from lps.validation.runner import run_checks
from lps.validation.values import (
    ACT_ACRONYM,
    LEFTOVER_SLOT,
    STATUTE,
    SUBTOTAL,
    TOTAL,
    evaluate_arithmetic,
    format_money,
    parse_date,
    parse_money,
)

__all__ = [
    "ACT_ACRONYM",
    "CHECKS",
    "LEFTOVER_SLOT",
    "STATUTE",
    "SUBTOTAL",
    "TOTAL",
    "CheckContext",
    "CheckFn",
    "evaluate_arithmetic",
    "format_money",
    "parse_date",
    "parse_money",
    "register",
    "run_checks",
]
