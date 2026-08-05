"""Measuring whether the system works, rather than asserting that it does.

  holdout     - learn from N-1 filings, measure the one held back.
  corruption  - seed a known defect, check that the QA layer reports it.
  calibration - sweep an induction threshold and report what each value costs.
  runner      - one document type, both suites, one report.
  report      - the result structures shared by the CLI, the app and the JSON.
"""

from __future__ import annotations

from lps.evaluation.calibration import DEFAULT_STEPS, Point, Sweep, sweep
from lps.evaluation.corruption import SUITE, Corruption, run_suite
from lps.evaluation.holdout import leave_one_out, measure
from lps.evaluation.report import CorruptionResult, DocTypeReport, EvalReport, HoldoutResult
from lps.evaluation.runner import complete_facts, evaluate_doc_type

__all__ = [
    "DEFAULT_STEPS",
    "SUITE",
    "Corruption",
    "CorruptionResult",
    "DocTypeReport",
    "EvalReport",
    "HoldoutResult",
    "Point",
    "Sweep",
    "complete_facts",
    "evaluate_doc_type",
    "leave_one_out",
    "measure",
    "run_suite",
    "sweep",
]
