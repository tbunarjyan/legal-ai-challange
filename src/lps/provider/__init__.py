"""Model backends behind one narrow interface.

  errors    - the failure classes the pipeline distinguishes.
  types     - Provider, Cache, Recorder, Budget, CallRecord.
  contract  - the single path every call takes: prompt, cache, validate, repair.
  remote    - what the live adapters share: keys, retries, error classification.
  cursor    - Cursor SDK adapter.
  openai    - OpenAI Responses API adapter.
  anthropic - Anthropic Messages API adapter.
  gemini    - Google Gemini adapter.
  fake      - the deterministic offline stand-in.
  catalog   - which backends are configured and usable, for the CLI and the app.

Which one is in use is `config.provider`. Nothing above this package knows.
"""

from __future__ import annotations

from lps.config import Config
from lps.provider.contract import cache_key, call_json, call_text, extract_json
from lps.provider.errors import BudgetExceeded, ContractError, ProviderRunError, ProviderStartupError
from lps.provider.fake import FakeProvider
from lps.provider.types import Budget, Cache, CallRecord, PageImage, Provider, Recorder

__all__ = [
    "Budget",
    "BudgetExceeded",
    "Cache",
    "CallRecord",
    "ContractError",
    "FakeProvider",
    "PageImage",
    "Provider",
    "ProviderRunError",
    "ProviderStartupError",
    "Recorder",
    "build_provider",
    "cache_key",
    "call_json",
    "call_text",
    "extract_json",
]


def build_provider(config: Config) -> Provider:
    """The adapter for the active backend.

    Every SDK is imported lazily, so running offline never needs any of them
    installed, and running on one backend never needs the other three.
    """
    if config.provider == "fake":
        return FakeProvider()

    if config.provider == "cursor":
        from lps.provider.cursor import CursorProvider

        return CursorProvider(config.backend, scratch_dir=config.scratch_dir)

    if config.provider == "openai":
        from lps.provider.openai import OpenAIProvider

        return OpenAIProvider(config.backend)

    if config.provider == "anthropic":
        from lps.provider.anthropic import AnthropicProvider

        return AnthropicProvider(config.backend)

    if config.provider == "gemini":
        from lps.provider.gemini import GeminiProvider

        return GeminiProvider(config.backend)

    raise ProviderStartupError(f"No adapter for provider '{config.provider}'.")
