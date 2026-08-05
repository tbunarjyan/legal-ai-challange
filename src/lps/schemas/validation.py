"""Results of the deterministic checks."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CheckResult(BaseModel):
    check: str
    invariant_id: str | None = None
    passed: bool
    severity: Literal["blocker", "warning"]
    message: str
    # Template elements the failure is attributable to, where the check can say.
    # A named element can be redrafted; an unnamed failure can only be escalated.
    elements: list[str] = Field(default_factory=list)


class ValidationReport(BaseModel):
    results: list[CheckResult] = Field(default_factory=list)

    def blockers(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed and r.severity == "blocker"]

    def warnings(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed and r.severity == "warning"]

    @property
    def passed(self) -> bool:
        return not self.blockers()
