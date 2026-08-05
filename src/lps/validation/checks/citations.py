"""Statutory citations, checked against what the corpus actually contains."""

from __future__ import annotations

from lps.validation.registry import CheckContext, register
from lps.validation.values import ACT_ACRONYM, STATUTE


@register("statute_whitelist")
def statute_whitelist(ctx: CheckContext, params: dict) -> tuple[bool, str]:
    """No statute may appear that was not seen in the learned corpus.

    This is how the system notices it has drifted outside what it has evidence
    for. It cannot judge whether a citation is legally correct.
    """
    known = set(ctx.template.style.known_statutes)
    if not known:
        return True, "No statute whitelist learned for this document type."
    found = {match.strip() for match in STATUTE.findall(ctx.rendered.text)} | set(
        ACT_ACRONYM.findall(ctx.rendered.text)
    )
    unknown = sorted(found - known)
    if unknown:
        return False, f"Statutes not present in the learned corpus: {', '.join(unknown)}"
    return True, f"All {len(found)} statute reference(s) are known."
