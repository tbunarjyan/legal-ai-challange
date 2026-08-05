"""Shared machinery for the two flows.

Failure and conflict rules the flows implement with these pieces:

  * A deterministic validator beats any agent. Blockers are never argued away.
  * Template QA (evidence) beats the synthesizer when wording or support disagree.
  * The critic reports; the drafter redrafts at most once, seeing the findings that
    rejected its previous attempt. One loop, never more, so it cannot oscillate and
    the cost stays bounded.
  * Blockers a redraft cannot fix (a missing intake value) escalate to a human
    immediately instead of burning calls.
  * Each override is recorded as a ConflictEvent on the run result for the UI.
  * Per-stage degradation, decided per stage rather than globally.
"""

from __future__ import annotations

from lps.agents import AgentContext
from lps.config import Config
from lps.provider import (
    Budget,
    BudgetExceeded,
    Cache,
    ContractError,
    ProviderRunError,
    ProviderStartupError,
    build_provider,
)
from lps.settings import setting
from lps.storage import FileCache, Store

MAX_WORKERS: int = int(setting("budget.max_workers"))
AGENT_FAILURES = (ContractError, ProviderRunError, ProviderStartupError, BudgetExceeded)


class PipelineError(RuntimeError):
    """A flow could not produce its artifact at all."""


def agent_context(
    config: Config, store: Store | None, cache: Cache | None, run_id: str, limit: int
) -> AgentContext:
    return AgentContext(
        config=config,
        provider=build_provider(config),
        budget=Budget(limit=limit),
        cache=cache,
        recorder=store,
        run_id=run_id,
    )


def default_cache(config: Config) -> Cache:
    return FileCache(config.cache_dir)
