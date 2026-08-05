"""Rendering a template into a document.

  conditions - the fixed grammar for conditional sections and clauses.
  writer     - line collection plus the provenance map.
  ledger     - arithmetic for the amounts the document computes about itself.
  renderer   - the walk over the template.
"""

from __future__ import annotations

from lps.rendering.conditions import evaluate_condition
from lps.rendering.ledger import Ledger
from lps.rendering.renderer import DEGRADED_MARKER, render, substitute
from lps.rendering.writer import Writer

__all__ = [
    "DEGRADED_MARKER",
    "Ledger",
    "Writer",
    "evaluate_condition",
    "render",
    "substitute",
]
