"""Attributing a lawyer's edits back to the template elements responsible.

The generated document carries a provenance map, so a diff between what the system
produced and what the lawyer filed can be traced to the element that produced each
line.

Attribution is a heuristic: a diff hunk can straddle element boundaries. That is
why every attribution is shown to the lawyer for confirmation and why promotion is
gated, so a mis-attribution cannot silently rewrite a firm template.
"""

from __future__ import annotations

from difflib import SequenceMatcher

from lps.schemas import EditAttribution, RenderedDoc

KIND_BY_PROVENANCE = {
    "fixed": "fixed_span",
    "slot_line": "slot_value",
    "header": "slot_value",
    "generated": "generated_span",
}


def attribute_edits(rendered: RenderedDoc, final_text: str) -> list[EditAttribution]:
    """Diff the delivered document against the generated one, per element."""
    before_lines = rendered.text.splitlines()
    after_lines = final_text.splitlines()
    attributions: list[EditAttribution] = []

    matcher = SequenceMatcher(None, before_lines, after_lines)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue

        # A lawyer editing three consecutive lines produces one hunk covering three
        # different elements. When the line counts line up, the hunk is split so each
        # edit reaches the element that wrote it; otherwise it stays whole.
        if tag == "replace" and (i2 - i1) == (j2 - j1) and i2 - i1 > 1:
            for offset in range(i2 - i1):
                attributions.extend(
                    _attribute(rendered, tag, before_lines[i1 + offset], after_lines[j1 + offset], i1 + offset + 1)
                )
            continue

        entry_line = i1 + 1  # provenance line numbers are 1-based
        attributions.extend(
            _attribute(
                rendered,
                tag,
                "\n".join(before_lines[i1:i2]),
                "\n".join(after_lines[j1:j2]),
                entry_line,
                fallback_line=i2 if i2 > i1 else None,
            )
        )

    return attributions


def _attribute(
    rendered: RenderedDoc,
    tag: str,
    before: str,
    after: str,
    line: int,
    fallback_line: int | None = None,
) -> list[EditAttribution]:
    before, after = before.strip(), after.strip()
    if not before and not after:
        return []

    entry = rendered.element_at(line) or (rendered.element_at(fallback_line) if fallback_line else None)
    if entry is None:
        return [EditAttribution(kind="unattributed", before=before, after=after)]

    return [
        EditAttribution(
            kind=KIND_BY_PROVENANCE.get(entry.kind, "unattributed"),  # type: ignore[arg-type]
            element_id=entry.element_id,
            before=before,
            after=after,
            note=f"{tag} within section '{entry.section_id}'",
        )
    ]
