"""What every agent call needs beyond its own input."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from lps.config import Config
from lps.provider import Budget, Cache, Provider, Recorder, call_json


@dataclass
class AgentContext:
    config: Config
    provider: Provider
    budget: Budget | None = None
    cache: Cache | None = None
    recorder: Recorder | None = None
    run_id: str = "adhoc"

    def call(
        self,
        role: str,
        payload: dict,
        schema: type[BaseModel],
        check: Callable[[BaseModel], str] | None = None,
    ):
        return call_json(
            self.provider,
            role,
            payload,
            schema,
            config=self.config,
            budget=self.budget,
            cache=self.cache,
            recorder=self.recorder,
            run_id=self.run_id,
            check=check,
        )
