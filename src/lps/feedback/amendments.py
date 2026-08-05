"""What happens to an attributed edit.

  slot value      -> an intake or extraction correction. Recorded against the slot,
                     no template change: the wording was right, the input was wrong.
  fixed span      -> a proposed amendment. Needs support from more than one run, or
                     explicit approval, before it changes the template.
  generated span  -> a style exemplar. The last few (before, after) pairs are fed
                     back into the drafter's prompt.
"""

from __future__ import annotations

import uuid

from lps.schemas import Amendment, EditAttribution, FixedSpan, Template
from lps.settings import setting
from lps.storage import Store

PROMOTION_THRESHOLD: int = int(setting("feedback.promotion_threshold"))


def record_feedback(store: Store, template: Template, attributions: list[EditAttribution]) -> list[Amendment]:
    """Route confirmed attributions to the right place. Returns pending amendments."""
    amendments: list[Amendment] = []

    for attribution in attributions:
        if attribution.kind == "fixed_span" and attribution.element_id:
            amendment = store.feedback.upsert_amendment(
                Amendment(
                    amendment_id=f"amd-{uuid.uuid4().hex[:8]}",
                    template_id=template.template_id,
                    element_id=attribution.element_id,
                    before=attribution.before,
                    after=attribution.after,
                )
            )
            amendments.append(amendment)
        elif attribution.kind == "generated_span" and attribution.element_id:
            store.feedback.add_style_feedback(
                template.template_id, attribution.element_id, attribution.before, attribution.after
            )
        elif attribution.kind == "slot_value" and attribution.element_id:
            store.feedback.add_slot_correction(
                template.template_id, attribution.element_id, attribution.before, attribution.after
            )

    return amendments


def promote_amendments(
    store: Store,
    template: Template,
    *,
    threshold: int = PROMOTION_THRESHOLD,
    force_ids: set[str] | None = None,
) -> Template | None:
    """Fold qualifying amendments into a new template version.

    Append-only: the active template is never mutated. Returns the new draft
    version, or None when nothing qualifies.
    """
    force_ids = force_ids or set()
    rows = [
        row
        for row in store.feedback.list_amendments(template.template_id)
        if row["status"] == "pending" and (row["support"] >= threshold or row["amendment_id"] in force_ids)
    ]
    if not rows:
        return None

    new_version = template.model_copy(deep=True)
    new_version.version = store.templates.next_version(template.doc_type)
    new_version.parent_version = template.version
    new_version.template_id = f"{template.doc_type}-v{new_version.version}"
    new_version.status = "draft"
    new_version.approved_by = None

    applied = 0
    for row in rows:
        for _, block in new_version.blocks():
            if isinstance(block, FixedSpan) and block.element_id == row["element_id"]:
                block.text = row["after"]
                block.needs_review = True
                applied += 1
                break
        store.feedback.set_amendment_status(row["amendment_id"], "approved")

    if not applied:
        return None

    store.templates.save(new_version)
    return new_version
