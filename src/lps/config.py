"""The resolved view of `config.yaml`: paths, the active backend, budgets.

Loaded once and passed explicitly. Nothing here decides anything; it reads the
configuration file and turns it into the objects the rest of the system uses.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from lps.settings import PACKAGE_ROOT, PROJECT_ROOT, ConfigError, section, setting

__all__ = [
    "Backend",
    "Config",
    "ConfigError",
    "DOC_TYPES",
    "DOC_TYPE_LABELS",
    "OFFLINE_PROVIDER",
    "PACKAGE_ROOT",
    "PROJECT_ROOT",
    "PROVIDERS",
    "load_backend",
    "load_config",
    "resolve_provider",
]

OFFLINE_PROVIDER = "fake"

# code -> corpus sub-directory, and code -> lawyer-facing label.
DOC_TYPES: dict[str, str] = {code: spec["directory"] for code, spec in section("doc_types").items()}
DOC_TYPE_LABELS: dict[str, str] = {code: spec["label"] for code, spec in section("doc_types").items()}

PROVIDERS: tuple[str, ...] = tuple(section("provider.backends"))


@dataclass(frozen=True)
class Backend:
    """One model backend as configured, with its key already looked up."""

    name: str
    models: dict[str, str]
    api_key_env: str | None = None
    api_key: str | None = None
    package: str | None = None
    max_retries: int = 2
    temperature: float | None = None
    max_output_tokens: int | None = None
    timeout_seconds: float | None = None

    @property
    def needs_key(self) -> bool:
        return self.api_key_env is not None

    @property
    def ready(self) -> bool:
        """Whether a run on this backend can start."""
        return not self.needs_key or bool(self.api_key)


def load_backend(name: str) -> Backend:
    if name not in PROVIDERS:
        raise ConfigError(f"Unknown provider '{name}'. Configured: {', '.join(PROVIDERS)}.")
    spec = section(f"provider.backends.{name}")
    key_env = spec.get("api_key_env")
    return Backend(
        name=name,
        models=dict(spec["models"]),
        api_key_env=key_env,
        api_key=os.environ.get(key_env) if key_env else None,
        package=spec.get("package"),
        max_retries=int(spec.get("max_retries", 2)),
        temperature=spec.get("temperature"),
        max_output_tokens=spec.get("max_output_tokens"),
        timeout_seconds=spec.get("timeout_seconds"),
    )


def resolve_provider(requested: str | None = None) -> str:
    """Which backend to use: the argument, then LPS_PROVIDER, then the file.

    `auto` means the first backend in `provider.auto_order` whose key is set, and
    the offline stand-in when none is. That is what makes any one of the four keys
    enough to run the system.
    """
    choice = requested or os.environ.get("LPS_PROVIDER") or setting("provider.active")
    if choice != "auto":
        if choice not in PROVIDERS:
            raise ConfigError(f"Unknown provider '{choice}'. Configured: {', '.join(PROVIDERS)}.")
        return choice

    for name in setting("provider.auto_order"):
        if load_backend(name).ready:
            return name
    return OFFLINE_PROVIDER


@dataclass
class Config:
    root: Path = PROJECT_ROOT
    provider: str = OFFLINE_PROVIDER
    backend: Backend = field(default_factory=lambda: load_backend(OFFLINE_PROVIDER))
    budget: dict[str, int] = field(default_factory=lambda: dict(section("budget")))

    @property
    def api_key(self) -> str | None:
        return self.backend.api_key

    @property
    def corpus_dir(self) -> Path:
        return self._path("corpus")

    @property
    def prompts_dir(self) -> Path:
        return self._path("prompts")

    @property
    def data_dir(self) -> Path:
        return self._path("data")

    @property
    def cache_dir(self) -> Path:
        return self._path("cache")

    @property
    def db_path(self) -> Path:
        return self.data_dir / setting("paths.database")

    @property
    def scratch_dir(self) -> Path:
        return self.data_dir / setting("paths.scratch")

    def _path(self, name: str) -> Path:
        return self.root / setting(f"paths.{name}")

    def model_for(self, role: str) -> str:
        models = self.backend.models
        if role not in models:
            raise ConfigError(
                f"No model configured for role '{role}' on the {self.provider} backend. "
                f"Add it under provider.backends.{self.provider}.models in config.yaml."
            )
        return models[role]

    def ensure_dirs(self) -> None:
        for directory in (self.data_dir, self.cache_dir, self.scratch_dir):
            directory.mkdir(parents=True, exist_ok=True)


def load_config(provider: str | None = None, root: Path | None = None) -> Config:
    name = resolve_provider(provider)
    config = Config(
        root=root or PROJECT_ROOT,
        provider=name,
        backend=load_backend(name),
        budget=dict(section("budget")),
    )
    config.ensure_dirs()
    return config
