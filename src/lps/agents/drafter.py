"""Writes the prose of one generated span.

The drafter never receives fixed legal language as editable text, so it cannot
alter a locked clause even in principle. It does receive the lines that surround
its gap as read-only context, because a section is usually several gaps separated
by shared lines and a drafter working blind repeats its neighbours. On a redraft it
also receives the findings that rejected its previous attempt, and where lawyers
have rewritten this same span before, those (before, after) pairs travel with the
request as style exemplars.
"""

from __future__ import annotations

from lps.schemas import CaseFacts, DraftedSpan, Finding, GeneratedSpan
from lps.agents.context import AgentContext


def draft(
    ctx: AgentContext,
    span: GeneratedSpan,
    facts: CaseFacts,
    *,
    context: dict | None = None,
    previous_text: str | None = None,
    findings: list[Finding] | None = None,
    style_edits: list[dict[str, str]] | None = None,
) -> DraftedSpan:
    payload: dict = {
        "element_id": span.element_id,
        "instruction": span.instruction,
        "constraints": span.constraints,
        "required_inputs": span.required_inputs,
        "case_facts": {**facts.values, **facts.narrative},
        "style_exemplars": [source.text for source in span.style_exemplars],
        "surrounding_context": context or {},
    }

    if previous_text is not None:
        payload["previous_attempt"] = previous_text
    if findings:
        payload["rejected_because"] = [
            {"kind": finding.kind, "evidence": finding.evidence, "suggested_fix": finding.suggested_fix}
            for finding in findings
        ]
    if style_edits:
        payload["lawyer_edits_on_this_element"] = style_edits

    return ctx.call("drafter", payload, DraftedSpan, _cited_real_facts(payload["case_facts"]))


def _cited_real_facts(facts: dict):
    """Hold the drafter to the citation the prompt asks it for.

    `facts_used` is the drafter's account of which case facts it worked from, and
    it is the only handle a reviewer has on where a sentence came from. A key that
    is not in the case file means the account is wrong, and an account that can be
    wrong for free is worth nothing, so it goes back for repair.
    """

    def check(result: DraftedSpan) -> str:
        invented = sorted(key for key in result.facts_used if key not in facts)
        if not invented:
            return ""
        return (
            f"`facts_used` cites {len(invented)} key(s) that are not in the case file: "
            f"{', '.join(invented[:8])}. Cite only the keys you were given, and only the "
            f"ones you actually used."
        )

    return check
