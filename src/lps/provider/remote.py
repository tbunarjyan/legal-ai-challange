"""What the four live adapters have in common.

Each backend differs only in how a prompt is sent and how its SDK reports
trouble. Everything else - refusing to start without a key, retrying what is
worth retrying, and turning a vendor exception into one of this system's two
failure classes - is decided once, here.

The two failure classes are kept apart because the pipeline treats them
differently:

  ProviderStartupError - the call never reached a model, or never could: no key,
                         a missing SDK, a wrong model ID, a rejected key. Retrying
                         will not help, so it is not retried.
  ProviderRunError     - the call reached the backend and did not come back with
                         usable text. Retried while the SDK says it is transient,
                         then handed up for the pipeline to decide what a failed
                         stage means.
"""

from __future__ import annotations

import time
from importlib import import_module
from types import ModuleType

from lps.config import Backend
from lps.observability import provider_log
from lps.provider.errors import ProviderRunError, ProviderStartupError
from lps.provider.types import PageImage

# Statuses worth another attempt: throttling, contention, and a backend having a
# bad minute. Every other 4xx is a request this code will keep getting wrong.
RETRY_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504})
# Statuses that mean the configuration is wrong rather than the backend unwell.
CONFIG_STATUS = frozenset({400, 401, 403, 404, 422})


class RemoteProvider:
    """A live backend. Subclasses implement `_send` and name their SDK."""

    name = ""
    module = ""
    # Set by an adapter that can put a page image in front of its model. Off by
    # default so a new backend is text-only until someone implements it, rather
    # than silently dropping the image and transcribing a blank page.
    vision = False

    def __init__(self, backend: Backend):
        if not backend.api_key:
            raise ProviderStartupError(
                f"{backend.api_key_env} is not set, so the {backend.name} backend cannot start. "
                f"Put it in .env, or run with --provider fake for the offline path."
            )
        self.backend = backend
        self.sdk = self._import()
        self.transient = self._transient_types(self.sdk)
        self.client = self._build_client(self.sdk)

    # --- the two things a backend has to say for itself ---------------------

    def _build_client(self, sdk: ModuleType) -> object:
        raise NotImplementedError

    def _send(self, role: str, prompt: str, model: str, image: PageImage | None = None) -> str:
        raise NotImplementedError

    def _transient_types(self, sdk: ModuleType) -> tuple[type[BaseException], ...]:
        """SDK exceptions that are worth another attempt regardless of status."""
        return ()

    def models(self) -> list[str]:
        """Model IDs this key can use. Empty when the backend will not say."""
        return []

    def sees_images(self) -> bool:
        return self.vision

    # --- the shared path ----------------------------------------------------

    def complete(
        self, role: str, prompt: str, payload: dict, model: str, image: PageImage | None = None
    ) -> str:
        if image is not None and not self.vision:
            raise ProviderStartupError(
                f"The {self.name} adapter cannot send page images, so role '{role}' has "
                f"nothing to read. Ask it with provider.sees_images() first."
            )
        attempt = 0
        while True:
            try:
                text = self._send(role=role, prompt=prompt, model=model, image=image)
            except (ProviderRunError, ProviderStartupError):
                # An adapter that has already classified a failure is believed.
                raise
            except Exception as error:  # vendor SDKs raise their own hierarchies
                status = status_of(error)
                if status in CONFIG_STATUS:
                    raise ProviderStartupError(
                        f"The {self.name} backend rejected the call for role '{role}' "
                        f"with model '{model}': {error}"
                    ) from error
                attempt += 1
                if not self._retryable(error, status) or attempt > self.backend.max_retries:
                    raise self._failure(role, model, error) from error
                delay = retry_delay(error, attempt)
                provider_log.warning(
                    "%s %s attempt %d failed (%s), retrying in %.0fs: %s",
                    self.name, role, attempt, status or "no status", delay, error,
                )
                time.sleep(delay)
                continue

            if not text.strip():
                raise ProviderRunError(f"The {self.name} backend returned no text for role '{role}'.")
            return text

    def _retryable(self, error: Exception, status: int | None) -> bool:
        return isinstance(error, self.transient) or status in RETRY_STATUS

    def _failure(self, role: str, model: str, error: Exception) -> Exception:
        """The failure class for an exhausted call. Overridden where the SDK is
        specific enough to say the run never started at all."""
        return ProviderRunError(f"Call for role '{role}' failed on {self.name} with model '{model}': {error}")

    def _import(self) -> ModuleType:
        try:
            return import_module(self.module)
        except ImportError as error:
            package = self.backend.package or self.module
            raise ProviderStartupError(
                f"The {self.name} backend needs the '{package}' package: pip install {package}"
            ) from error


def status_of(error: object) -> int | None:
    """The HTTP status behind an SDK exception, whatever the SDK calls it."""
    for attribute in ("status_code", "code", "status"):
        value = getattr(error, attribute, None)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return None


def retry_delay(error: object, attempt: int) -> float:
    """Honour a backend's own retry hint before falling back to backoff.

    Some SDKs type retry_after as a string, so a numeric value arrives as text.
    """
    for attribute in ("retry_after", "retry_after_seconds"):
        hint = getattr(error, attribute, None)
        if hint:
            try:
                seconds = float(hint)
            except (TypeError, ValueError):
                continue
            if seconds > 0:
                return seconds
    return float(2**attempt)
