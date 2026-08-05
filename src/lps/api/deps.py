"""What every request needs: a config for the chosen backend, and the store.

The store is a process-wide singleton per database file rather than per request.
SQLite is opened in WAL mode with a lock around it, so one connection serves the
request threads and the job threads at once - and opening a second connection per
request would mean a writer waiting on a writer for no reason.
"""

from __future__ import annotations

import threading
from pathlib import Path

from lps.config import Config, load_config
from lps.pipeline import default_cache
from lps.provider import Cache
from lps.storage import NullCache, Store

_stores: dict[str, Store] = {}
_lock = threading.Lock()


def get_store(db_path: Path) -> Store:
    key = str(db_path)
    with _lock:
        if key not in _stores:
            _stores[key] = Store(db_path)
        return _stores[key]


def close_stores() -> None:
    with _lock:
        for store in _stores.values():
            store.close()
        _stores.clear()


def get_config(provider: str | None = None) -> Config:
    """The configuration for one request.

    `provider` overrides `provider.active` for this call only, which is what the
    backend selector in the UI sends. Everything else comes from config.yaml, so
    the file stays the single place a developer configures the system.
    """
    return load_config(provider=provider)


def get_cache(config: Config, use_cache: bool = True) -> Cache:
    return default_cache(config) if use_cache else NullCache()


def context(provider: str | None = None, use_cache: bool = True) -> tuple[Config, Store, Cache]:
    """The three things a pipeline call needs, resolved together."""
    config = get_config(provider)
    return config, get_store(config.db_path), get_cache(config, use_cache)
