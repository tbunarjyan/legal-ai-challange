"""The check registry.

Each check is registered by name and referenced from Template.invariants, which
keeps the invariant list data rather than code while staying executable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from lps.schemas import CaseFacts, RenderedDoc, Template


@dataclass
class CheckContext:
    template: Template
    facts: CaseFacts
    rendered: RenderedDoc


# A check reports whether it passed and why. It may also name the template
# elements at fault, which is what lets a failure be sent back for a redraft
# instead of only being escalated; most properties are not attributable to one
# element, so the third value is optional.
CheckOutcome = tuple[bool, str] | tuple[bool, str, list[str]]
CheckFn = Callable[[CheckContext, dict], CheckOutcome]
CHECKS: dict[str, CheckFn] = {}


def register(name: str) -> Callable[[CheckFn], CheckFn]:
    def decorator(function: CheckFn) -> CheckFn:
        CHECKS[name] = function
        return function

    return decorator
