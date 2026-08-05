"""Templates: read a version, approve one, and read the amendments proposed for it."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lps.api.deps import context
from lps.api.models import (
    AmendmentRow,
    ApproveRequest,
    PromoteRequest,
    SlotCorrectionRow,
    TemplateSummary,
    WordingRequest,
    template_summary,
)
from lps.feedback import promote_amendments
from lps.schemas import FixedSpan, Template

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateSummary])
def list_templates(doc_type: str | None = None) -> list[TemplateSummary]:
    _, store, _ = context()
    summaries = []
    for row in store.templates.list():
        if doc_type and row["doc_type"] != doc_type:
            continue
        template = store.templates.get(row["template_id"])
        if template:
            summaries.append(template_summary(template, created_at=row["created_at"]))
    return summaries


@router.get("/{template_id}", response_model=Template)
def read_template(template_id: str) -> Template:
    """The whole template, as the pipeline produced it.

    Returned unchanged rather than reshaped: the Template model is what every
    other part of the system reads, and the review screen has to show all of it -
    fixed spans, slots, gaps, invariants and support counts.
    """
    _, store, _ = context()
    template = store.templates.get(template_id)
    if template is None:
        raise HTTPException(404, f"No template '{template_id}'.")
    return template


@router.post("/{template_id}/approve", response_model=TemplateSummary)
def approve_template(template_id: str, request: ApproveRequest) -> TemplateSummary:
    _, store, _ = context()
    if not request.approved_by.strip():
        raise HTTPException(422, "Approval needs a name: it is recorded on the template.")
    template = store.templates.activate(template_id, request.approved_by.strip())
    if template is None:
        raise HTTPException(404, f"No template '{template_id}'.")
    return template_summary(template)


@router.post("/{template_id}/wording", response_model=Template)
def choose_wording(template_id: str, request: WordingRequest) -> Template:
    """Settle a span the corpus wrote more than one way.

    A draft is edited in place; an active template is not, because other documents
    already cite it by id, and a wording that changes after the fact would make
    those citations mean two different things. The text must be one the corpus
    actually used: this screen settles a disagreement between filings, it does not
    author new legal language.
    """
    _, store, _ = context()
    template = store.templates.get(template_id)
    if template is None:
        raise HTTPException(404, f"No template '{template_id}'.")
    if not request.chosen_by.strip():
        raise HTTPException(422, "Choosing a wording needs a name: it is recorded on the element.")
    if template.status == "active":
        raise HTTPException(
            409,
            f"{template_id} is active, and an active version is never rewritten. Record the wording "
            "as an edit on a document instead; agreed edits are promoted into a new version.",
        )

    span = next(
        (
            block
            for _, block in template.blocks()
            if isinstance(block, FixedSpan) and block.element_id == request.element_id
        ),
        None,
    )
    if span is None:
        raise HTTPException(404, f"Template '{template_id}' has no fixed element '{request.element_id}'.")
    if request.text not in span.variants:
        raise HTTPException(
            422,
            f"'{request.element_id}' was never written that way in the corpus, so it is not a "
            "wording this screen can choose. New language belongs in a document edit, which is "
            "attributed and needs its own support before it becomes the template's.",
        )

    span.text = request.text
    span.chosen_by = request.chosen_by.strip()
    span.needs_review = False
    store.templates.save(template)
    return template


@router.get("/{template_id}/amendments", response_model=list[AmendmentRow])
def list_amendments(template_id: str) -> list[AmendmentRow]:
    _, store, _ = context()
    return [AmendmentRow(**dict(row)) for row in store.feedback.list_amendments(template_id)]


@router.get("/{template_id}/slot-corrections", response_model=list[SlotCorrectionRow])
def list_slot_corrections(template_id: str) -> list[SlotCorrectionRow]:
    """Values a lawyer had to fix. Not template changes - signals about the intake."""
    _, store, _ = context()
    return [SlotCorrectionRow(**dict(row)) for row in store.feedback.slot_corrections(template_id)]


@router.post("/{template_id}/amendments/promote", response_model=TemplateSummary | None)
def promote(template_id: str, request: PromoteRequest) -> TemplateSummary | None:
    """Fold agreed amendments into a new draft version.

    Returns null when nothing met the threshold, which is the normal answer for a
    single edit and not an error.
    """
    _, store, _ = context()
    template = store.templates.get(template_id)
    if template is None:
        raise HTTPException(404, f"No template '{template_id}'.")

    promoted = promote_amendments(store, template, force_ids=set(request.force_ids))
    return template_summary(promoted) if promoted else None
