"""Cursor SDK adapter.

Uses the one-shot `Agent.prompt` shape: it disposes itself, which removes the
leaked-executor failure mode that matters in a long-running server process and
makes the calls safe to run in a thread pool.

The SDK is specific about which half of a call went wrong, so both halves keep
their own failure class:
  CursorAgentError        -> the run never started. Retryable per the SDK flag.
  result.status != finished -> the run ran and did not deliver. Not retried here;
                             the pipeline decides what a failed stage means.
"""

from __future__ import annotations

from pathlib import Path
from types import ModuleType

from lps.config import Backend
from lps.provider.errors import ProviderRunError, ProviderStartupError
from lps.provider.remote import RemoteProvider
from lps.provider.types import PageImage

FINISHED = "finished"


class CursorProvider(RemoteProvider):
    name = "cursor"
    module = "cursor_sdk"

    def __init__(self, backend: Backend, scratch_dir: Path):
        self.scratch_dir = scratch_dir
        self.scratch_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(backend)

    def _build_client(self, sdk: ModuleType) -> object:
        # Agents are one-shot, so there is no client to hold. What is worth
        # holding is the options factory.
        return sdk

    def _transient_types(self, sdk: ModuleType) -> tuple[type[BaseException], ...]:
        # Retryability is a flag on the error, not a class, so it is decided in
        # `_retryable` instead.
        return ()

    def _retryable(self, error: Exception, status: int | None) -> bool:
        if isinstance(error, self.sdk.CursorAgentError):
            return bool(getattr(error, "is_retryable", False))
        return False

    def _failure(self, role: str, model: str, error: Exception) -> Exception:
        return ProviderStartupError(f"Agent run did not start for role '{role}': {error}")

    def _send(self, role: str, prompt: str, model: str, image: PageImage | None = None) -> str:
        options = self.sdk.AgentOptions(
            api_key=self.backend.api_key,
            model=model,
            # Set explicitly: the SDK defaults to local when neither runtime is
            # given, and an accidental runtime is a silent failure.
            local=self.sdk.LocalAgentOptions(cwd=str(self.scratch_dir)),
        )
        result = self.sdk.Agent.prompt(prompt, options)

        # 'finished' is the only success. 'error', 'cancelled' and 'expired' all
        # mean the run executed and did not deliver.
        status = str(getattr(result, "status", ""))
        if status != FINISHED:
            raise ProviderRunError(
                f"Agent run for role '{role}' ended as '{status}' (run {getattr(result, 'id', '?')})."
            )
        return getattr(result, "result", "") or ""

    def models(self) -> list[str]:
        try:
            models = self.sdk.Cursor.models.list(api_key=self.backend.api_key)
        except Exception:
            return []
        ids = (getattr(model, "id", None) or (model.get("id") if isinstance(model, dict) else None) for model in models)
        return sorted(str(identifier) for identifier in ids if identifier)
