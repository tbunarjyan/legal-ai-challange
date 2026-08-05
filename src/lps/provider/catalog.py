"""What the configured backends look like from outside a run.

The CLI and the app both need to answer the same question before anything is
spent: which backends could run right now, on which models, and is the model
named in config.yaml one this key can actually use.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from lps.config import OFFLINE_PROVIDER, PROVIDERS, Backend, load_backend, resolve_provider


@dataclass
class BackendStatus:
    backend: Backend
    active: bool
    # Whether the backend was actually asked about itself.
    checked: bool = False
    # Live model IDs, when the backend was asked and answered.
    available: list[str] = field(default_factory=list)
    # Configured models the backend does not offer this key.
    unknown_models: list[str] = field(default_factory=list)
    # Why the backend could not be reached at all.
    error: str = ""

    @property
    def name(self) -> str:
        return self.backend.name

    @property
    def state(self) -> str:
        """Never claims more than was established.

        A backend that answers a list call but not with a list of models is
        reported as unverified rather than ready, because 'ready' would otherwise
        mean two different things.
        """
        if not self.backend.needs_key:
            return "offline"
        if not self.backend.ready:
            return "no key"
        if self.error:
            return "unreachable"
        if self.unknown_models:
            return "stale model"
        if not self.checked:
            return "has key"
        return "verified" if self.available else "no model list"


def survey(check: bool = False) -> list[BackendStatus]:
    """Every configured backend. With `check`, also asks each one for its models.

    Asking costs one cheap list call per backend that has a key, which is the
    only way to catch a model ID that has been renamed or is not on this plan.
    """
    active = resolve_provider()
    statuses: list[BackendStatus] = []

    for name in PROVIDERS:
        backend = load_backend(name)
        status = BackendStatus(backend=backend, active=name == active)
        if check and backend.ready and name != OFFLINE_PROVIDER:
            _check(status)
        statuses.append(status)
    return statuses


def _check(status: BackendStatus) -> None:
    from lps.config import Config
    from lps.provider import build_provider

    config = Config(provider=status.name, backend=status.backend)
    status.checked = True
    try:
        provider = build_provider(config)
        status.available = provider.models()
    except Exception as error:
        status.error = str(error)
        return

    if status.available:
        status.unknown_models = sorted(
            {model for model in status.backend.models.values() if model not in status.available}
        )
