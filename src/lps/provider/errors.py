"""Failure classes, kept apart because the pipeline treats them differently."""

from __future__ import annotations


class ProviderStartupError(RuntimeError):
    """The run never started: auth, config or network."""


class ProviderRunError(RuntimeError):
    """The run started and failed mid-flight."""


class ContractError(RuntimeError):
    """The model answered but never produced output matching the schema."""


class BudgetExceeded(RuntimeError):
    """The run hit its call ceiling."""
