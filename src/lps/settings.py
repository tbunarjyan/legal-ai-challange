"""Reader for the one configuration file.

`config.yaml` at the project root is the only place a tunable is written down.
This module reads it once and hands out values by dotted path. There is no
defaults dictionary here on purpose: a key that is missing from the file raises
`ConfigError` naming the key and the file, so nothing in the package can quietly
disagree with what the file says.

Set LPS_CONFIG to run against a different file.

API keys are the one thing that is not in the file, because they do not belong in
a repository. They are read from the environment, and from a `.env` beside the
configuration file if there is one, which is loaded when this module is imported.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
CONFIG_FILENAME = "config.yaml"
ENV_FILENAME = ".env"
MISSING = object()


class ConfigError(RuntimeError):
    """The configuration file is absent, unreadable or missing a key."""


def config_path() -> Path:
    override = os.environ.get("LPS_CONFIG")
    return Path(override).expanduser().resolve() if override else PROJECT_ROOT / CONFIG_FILENAME


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    file = Path(path)
    if not file.exists():
        raise ConfigError(f"No configuration file at {file}. Copy config.yaml from the repository root.")
    loaded = yaml.safe_load(file.read_text()) or {}
    if not isinstance(loaded, dict):
        raise ConfigError(f"{file} must contain a mapping at the top level.")
    return loaded


def settings() -> dict:
    """The whole file, as loaded."""
    return _load(str(config_path()))


def setting(path: str, default: Any = MISSING) -> Any:
    """A value by dotted path: `setting("induction.near_match_ratio")`.

    Raises unless a default is passed explicitly, which is reserved for keys a
    backend may legitimately not define.
    """
    node: Any = settings()
    for index, part in enumerate(path.split(".")):
        if not isinstance(node, dict) or part not in node:
            if default is not MISSING:
                return default
            missing = ".".join(path.split(".")[: index + 1])
            raise ConfigError(f"'{missing}' is not set in {config_path()}.")
        node = node[part]
    return node


def section(path: str) -> dict:
    """A mapping by dotted path, checked to be one."""
    node = setting(path)
    if not isinstance(node, dict):
        raise ConfigError(f"'{path}' in {config_path()} must be a mapping, got {type(node).__name__}.")
    return node


def reload() -> None:
    """Forget the cached file. For tests that write a configuration of their own."""
    _load.cache_clear()


def load_env(path: Path | None = None) -> None:
    """Read KEY=value lines from .env into the environment.

    A real environment variable always wins, so an export in the shell overrides
    the file rather than the other way round. Kept to a few lines instead of a
    dependency: this file only ever holds API keys.
    """
    file = path or PROJECT_ROOT / ENV_FILENAME
    if not file.exists():
        return

    for line in file.read_text().splitlines():
        entry = line.strip().removeprefix("export ")
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        key, _, value = entry.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()
