"""Turning induced evidence into a stored Template.

  candidates  - the ordered blocks of one section, shared by the payload and the builder.
  payload     - what the synthesiser agent is asked to judge.
  blocks      - one candidate -> one fixed / slot / generated block.
  derived     - values the document computes about itself.
  invariants  - the executable checks the template carries.
  builder     - assembly.
  matching    - matching a real document's lines against a template.
  qa          - holding the synthesiser to the evidence, and measuring coverage.
"""

from __future__ import annotations

from lps.templating.blocks import build_fixed, build_generated, build_slot
from lps.templating.builder import build_section, build_style, build_template, build_variables
from lps.templating.candidates import Candidate, classify, iter_candidates
from lps.templating.derived import classify_arithmetic, mark_computed
from lps.templating.invariants import build_invariants, derive_date_order, has_subtotals
from lps.templating.matching import LineMatch, LineMatcher, compile_pattern
from lps.templating.payload import synthesis_payload
from lps.templating.blocks import annotator_locks
from lps.templating.qa import QAIssue, QAReport, run_template_qa

__all__ = [
    "Candidate",
    "LineMatch",
    "LineMatcher",
    "QAIssue",
    "QAReport",
    "build_fixed",
    "build_generated",
    "build_invariants",
    "build_section",
    "build_slot",
    "build_style",
    "build_template",
    "build_variables",
    "classify",
    "classify_arithmetic",
    "compile_pattern",
    "derive_date_order",
    "has_subtotals",
    "iter_candidates",
    "mark_computed",
    "annotator_locks",
    "run_template_qa",
    "synthesis_payload",
]
