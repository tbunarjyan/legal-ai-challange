"""The narrow interfaces the rest of the system talks to.

Nothing above this package knows which provider it is calling, whether a cache is
in front of it, or where the trace goes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from lps.provider.errors import BudgetExceeded


@dataclass(frozen=True)
class PageImage:
    """One rendered page, on its way to a vision model."""

    png: bytes
    width: int
    height: int
    page_number: int

    @property
    def kilobytes(self) -> int:
        return len(self.png) // 1024


class Provider(Protocol):
    """A text-in, text-out model backend.

    `payload` is passed alongside the rendered `prompt` so the deterministic fake
    provider can answer from the structured input instead of parsing prose. The
    live adapters ignore it.
    """

    name: str

    def complete(self, role: str, prompt: str, payload: dict, model: str) -> str: ...

    def models(self) -> list[str]:
        """Model IDs this backend will accept. Empty when it does not say."""
        ...

    def sees_images(self) -> bool:
        """Whether `complete` accepts page images.

        Asked as a capability rather than inferred from the backend's name, because
        the offline stand-in and a text-only model need the same fallback and for
        the same reason.
        """
        ...


@dataclass
class CallRecord:
    """One model call, as stored in the trace."""

    run_id: str
    role: str
    model: str
    prompt_version: str
    prompt_hash: str
    cache_hit: bool
    attempts: int
    latency_ms: int
    ok: bool
    error: str = ""
    raw: str = ""


class Cache(Protocol):
    def get(self, key: str) -> str | None: ...
    def put(self, key: str, value: str) -> None: ...


class Recorder(Protocol):
    def record_call(self, record: CallRecord) -> None: ...


@dataclass
class Budget:
    """Call ceiling for one run.

    Counted per attempt, not per logical call, so a run that keeps failing its
    contract cannot spend without limit.
    """

    limit: int
    used: int = 0
    log: list[str] = field(default_factory=list)

    def spend(self, role: str) -> None:
        if self.used >= self.limit:
            raise BudgetExceeded(f"Run hit its ceiling of {self.limit} model calls at role '{role}'.")
        self.used += 1
        self.log.append(role)
