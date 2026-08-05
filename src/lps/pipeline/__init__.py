"""Orchestration: two fixed state machines.

Not a planner. The workflow is linear and known ahead of time, so dynamic planning
would buy nothing and cost reproducibility, debuggability and budget
predictability.

  runtime  - the shared context, budget and failure classes.
  learn    - documents -> a stored draft template.
  generate - template + case facts -> a document awaiting review.
"""

from __future__ import annotations

from lps.pipeline.generate import GenerateResult, generate
from lps.pipeline.learn import MIN_DOCS_TO_LEARN, LearnResult, learn
from lps.pipeline.runtime import AGENT_FAILURES, MAX_WORKERS, PipelineError, agent_context, default_cache

__all__ = [
    "AGENT_FAILURES",
    "MAX_WORKERS",
    "MIN_DOCS_TO_LEARN",
    "GenerateResult",
    "LearnResult",
    "PipelineError",
    "agent_context",
    "default_cache",
    "generate",
    "learn",
]
