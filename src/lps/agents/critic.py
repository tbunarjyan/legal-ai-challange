"""Reads the drafted spans and reports. It never rewrites.

Exists because "this sentence asserts something the case facts do not support" is
not decidable by a string check, and because separating the writer from the
reviewer is what makes the review worth anything.
"""

from __future__ import annotations

from lps.schemas import CaseFacts, CritiqueResult, DraftedSpan
from lps.agents.context import AgentContext


def critique(ctx: AgentContext, drafts: list[DraftedSpan], facts: CaseFacts) -> CritiqueResult:
    payload = {
        "case_facts": {**facts.values, **facts.narrative},
        "spans": [{"element_id": item.element_id, "text": item.text} for item in drafts],
    }
    return ctx.call("critic", payload, CritiqueResult)
