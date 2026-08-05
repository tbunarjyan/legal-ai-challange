"""Importing this package is what populates the check registry."""

from __future__ import annotations

from lps.validation.checks import citations, dates, money, repetition, structure

__all__ = ["citations", "dates", "money", "repetition", "structure"]
