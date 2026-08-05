"""Reading the typed values out of rendered text. No eval(), no surprises."""

from __future__ import annotations

import re
from datetime import datetime

from lps.legal import ACT_ACRONYM, STATUTE
from lps.schemas import CaseFacts
from lps.settings import setting

MONEY_VALUE = re.compile(r"€\s?(\d[\d.,]*)")
SUBTOTAL = re.compile(r"\*\*Subtotal:\s*€\s?(\d[\d.,]*)\*\*", re.IGNORECASE)
TOTAL = re.compile(r"\*\*TOTAL[^:]*:\s*€\s?(\d[\d.,]*)\*\*", re.IGNORECASE)
LEFTOVER_SLOT = re.compile(r"\{[a-z0-9_]+\}")

DATE_FORMATS: tuple[str, ...] = tuple(setting("validation.date_formats"))


def parse_money(text: str) -> float | None:
    match = MONEY_VALUE.search(text)
    if not match:
        return None
    cleaned = match.group(1).replace(".", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def format_money(value: float) -> str:
    """Render an amount the way the corpus writes it: €39,000."""
    return f"€{value:,.0f}"


def parse_date(text: str) -> datetime | None:
    candidate = text.strip()
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(candidate, pattern)
        except ValueError:
            continue
    return None


def evaluate_arithmetic(expression: str, facts: CaseFacts) -> float | None:
    """Evaluate 'N * variable' or 'variable * N'."""
    parts = [part.strip() for part in expression.split("*")]
    if len(parts) != 2:
        return None
    factor: float | None = None
    variable: str | None = None
    for part in parts:
        try:
            factor = float(part)
        except ValueError:
            variable = part
    if factor is None or variable is None:
        return None
    value = parse_money(facts.get(variable, ""))
    return None if value is None else factor * value
