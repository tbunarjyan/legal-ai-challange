"""Generated documents, and the review loop that learns from a lawyer's edits."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from lps.api.deps import context
from lps.api.models import (
    AmendmentRow,
    Attribution,
    DocumentDetail,
    DocumentSummary,
    ExampleFacts,
    FinalTextRequest,
    ReviewResult,
    SlotCorrectionRow,
    attribution_of,
    template_summary,
)
from lps.feedback import attribute_edits, record_feedback
from lps.schemas import ValidationReport

router = APIRouter(tags=["documents"])


@router.get("/documents", response_model=list[DocumentSummary])
def list_documents(limit: int = 50) -> list[DocumentSummary]:
    _, store, _ = context()
    summaries = []
    for row in store.documents.list(limit=limit):
        full = store.documents.get(row["document_id"])
        summaries.append(
            DocumentSummary(
                document_id=row["document_id"],
                run_id=row["run_id"],
                template_id=row["template_id"],
                doc_type=row["doc_type"],
                created_at=row["created_at"],
                has_final_text=bool(full and full["final"]),
            )
        )
    return summaries


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def read_document(document_id: str) -> DocumentDetail:
    _, store, _ = context()
    row = store.documents.get(document_id)
    rendered = store.documents.rendered(document_id)
    if row is None or rendered is None:
        raise HTTPException(404, f"No document '{document_id}'.")

    template = store.templates.get(row["template_id"])
    validation = ValidationReport.model_validate_json(row["validation"]) if row["validation"] else None

    return DocumentDetail(
        document=DocumentSummary(
            document_id=row["document_id"],
            run_id=row["run_id"],
            template_id=row["template_id"],
            doc_type=row["doc_type"],
            created_at=row["created_at"],
            has_final_text=bool(row["final"]),
        ),
        rendered=rendered,
        final_text=row["final"] or "",
        checks=validation.results if validation else [],
        template=template_summary(template) if template else None,
    )


@router.post("/documents/{document_id}/attributions", response_model=list[Attribution])
def preview_attributions(document_id: str, request: FinalTextRequest) -> list[Attribution]:
    """Which template element each edit lands on, without recording anything.

    Separate from saving so the review screen can show a lawyer what their edit
    will be attributed to before they commit it - the diff is cheap and the
    consequence, a proposed amendment to the firm's template, is not.
    """
    _, store, _ = context()
    rendered = store.documents.rendered(document_id)
    if rendered is None:
        raise HTTPException(404, f"No document '{document_id}'.")
    return [attribution_of(edit) for edit in attribute_edits(rendered, request.final_text)]


@router.put("/documents/{document_id}/final", response_model=ReviewResult)
def save_final(document_id: str, request: FinalTextRequest) -> ReviewResult:
    """Record the filed text, attribute the edits, and propose amendments."""
    _, store, _ = context()
    row = store.documents.get(document_id)
    rendered = store.documents.rendered(document_id)
    if row is None or rendered is None:
        raise HTTPException(404, f"No document '{document_id}'.")

    template = store.templates.get(row["template_id"])
    if template is None:
        raise HTTPException(409, f"Document '{document_id}' refers to a template that is no longer stored.")

    attributions = attribute_edits(rendered, request.final_text)
    store.documents.save_final_text(document_id, request.final_text)
    record_feedback(store, template, attributions)

    return ReviewResult(
        attributions=[attribution_of(edit) for edit in attributions],
        amendments=[
            AmendmentRow(**dict(amendment))
            for amendment in store.feedback.list_amendments(template.template_id)
        ],
        slot_corrections=[
            SlotCorrectionRow(**dict(row)) for row in store.feedback.slot_corrections(template.template_id)
        ],
    )


@router.get("/examples/{doc_type}", response_model=list[ExampleFacts])
def list_examples(doc_type: str) -> list[ExampleFacts]:
    """Example case files, for prefilling the intake form."""
    import yaml

    config, _, _ = context()
    examples = []
    for path in sorted((config.root / "examples").glob(f"{doc_type}_*.yaml")):
        payload = yaml.safe_load(path.read_text()) or {}
        examples.append(
            ExampleFacts(
                name=path.stem,
                path=str(path.relative_to(config.root)),
                doc_type=str(payload.get("doc_type", doc_type)),
                values={key: str(value) for key, value in (payload.get("values") or {}).items()},
                narrative={key: str(value) for key, value in (payload.get("narrative") or {}).items()},
                include_optional=[str(item) for item in (payload.get("include_optional") or [])],
            )
        )
    return examples
