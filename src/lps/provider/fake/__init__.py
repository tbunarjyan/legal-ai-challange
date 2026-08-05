"""Deterministic stand-in for the model backend.

Used by the test suite and by offline eval runs so both are free, fast and
repeatable. It answers from the structured payload with plain rules.

It is not part of the demo path. What it validates is that the pipeline, schemas,
validators and orchestration are correct; it says nothing about real model
quality. Numbers produced with this provider are reported as such.
"""

from __future__ import annotations

import json

from lps.provider.fake.roles import HANDLERS
from lps.provider.types import PageImage


class FakeProvider:
    name = "fake"

    def complete(
        self, role: str, prompt: str, payload: dict, model: str, image: PageImage | None = None
    ) -> str:
        handler = HANDLERS.get(role)
        if handler is None:
            raise NotImplementedError(f"FakeProvider has no rule for role '{role}'.")
        return json.dumps(handler(payload), ensure_ascii=False)

    def models(self) -> list[str]:
        """No remote catalogue to report."""
        return []

    def sees_images(self) -> bool:
        """No vision, so PDF ingestion reads the text layer instead."""
        return False


__all__ = ["FakeProvider"]
