"""Logging, and the hook that lets a caller watch a run while it happens.

Until now nothing printed anything while it worked. The stage timeline and the
per-call trace went into SQLite and were read afterwards, which is what an audit
wants and no help at all to someone watching a spinner - especially on a live
backend, where one run is a minute of silence.

Both are now narrated from the two points every run already passes through: a
stage boundary, and a model call. Adding it there rather than sprinkling it means
a new stage or a new backend is narrated without anyone remembering to.
"""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass

from lps.settings import setting

ENV_LEVEL = "LPS_LOG_LEVEL"
FORMAT = "%(asctime)s %(levelname)-7s %(name)-11s %(message)s"
TIME_FORMAT = "%H:%M:%S"

log = logging.getLogger("lps")
run_log = logging.getLogger("lps.run")
call_log = logging.getLogger("lps.call")
provider_log = logging.getLogger("lps.provider")
ingest_log = logging.getLogger("lps.ingest")


@dataclass(frozen=True)
class StageEvent:
    """One stage boundary, as it is recorded."""

    run_id: str
    position: int
    stage: str
    status: str
    detail: str


def configured_level() -> int:
    """The log level: the environment first, then `observability.log_level`."""
    name = os.environ.get(ENV_LEVEL) or str(setting("observability.log_level"))
    resolved = logging.getLevelName(name.strip().upper())
    return resolved if isinstance(resolved, int) else logging.INFO


def setup_logging(level: int | None = None) -> None:
    """Send the `lps` logger to stderr, once.

    Idempotent because it is called from the CLI, from the API's startup and from
    tests, and a handler added per call would multiply every line. Propagation is
    off so that a host application's root handler - uvicorn installs one - does
    not print everything twice.
    """
    resolved = level if level is not None else configured_level()
    log.setLevel(resolved)
    log.propagate = False

    if log.handlers:
        for handler in log.handlers:
            handler.setLevel(resolved)
        return

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(resolved)
    handler.setFormatter(logging.Formatter(FORMAT, datefmt=TIME_FORMAT))
    log.addHandler(handler)


def describe_call(
    role: str, model: str, cache_hit: bool, attempts: int, latency_ms: int, ok: bool, error: str
) -> str:
    """One model call in one line: who, on what, how it went, what it cost in time."""
    if cache_hit:
        return f"{role:<11} {model} cached"
    outcome = "ok" if ok else f"FAILED {error}"
    repairs = "" if attempts <= 1 else f" after {attempts} attempts"
    return f"{role:<11} {model} {latency_ms}ms {outcome}{repairs}"
