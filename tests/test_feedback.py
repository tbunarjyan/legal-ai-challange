"""The feedback loop: attribute a lawyer's edits, then promote the repeated ones."""

from __future__ import annotations

from lps.feedback import PROMOTION_THRESHOLD, attribute_edits, promote_amendments, record_feedback
from lps.rendering import render
from lps.schemas import (
    CaseFacts,
    DraftedSpan,
    FixedSpan,
    GeneratedSpan,
    SectionSpec,
    SlotLine,
    Support,
    Template,
)

FULL = Support(count=2, total=2)


def template() -> Template:
    return Template(
        template_id="dps-v1",
        doc_type="dps",
        version=1,
        status="active",
        sections=[
            SectionSpec(
                section_id="relief_sought",
                canonical_title="RELIEF SOUGHT",
                presence="required",
                support=FULL,
                order_index=0,
                content=[
                    FixedSpan(element_id="relief_sought.00", text="- Award attorney's fees.", support=FULL),
                    SlotLine(
                        element_id="relief_sought.01", pattern="- Declare the dismissal of {termination_date} void.",
                        variables=["termination_date"], support=FULL,
                    ),
                    GeneratedSpan(element_id="relief_sought.02", instruction="Write it.", support=FULL),
                ],
            )
        ],
    )


def rendered_document():
    facts = CaseFacts(doc_type="dps", values={"termination_date": "June 30, 2026"})
    drafts = {"relief_sought.02": DraftedSpan(element_id="relief_sought.02", text="- Award damages for lost wages.")}
    return render(template(), facts, drafts)


def test_each_edit_is_attributed_to_the_element_that_produced_the_line():
    rendered = rendered_document()
    filed = (
        rendered.text.replace("- Award attorney's fees.", "- Award attorney's fees and court costs.")
        .replace("June 30, 2026", "July 31, 2026")
        .replace("- Award damages for lost wages.", "- Award damages for lost wages and benefits.")
    )

    attributions = attribute_edits(rendered, filed)
    by_kind = {item.kind: item for item in attributions}

    assert by_kind["fixed_span"].element_id == "relief_sought.00"
    assert by_kind["slot_value"].element_id == "relief_sought.01"
    assert by_kind["generated_span"].element_id == "relief_sought.02"


def test_an_unedited_document_produces_no_attributions():
    rendered = rendered_document()
    assert attribute_edits(rendered, rendered.text) == []


def test_a_fixed_span_edit_becomes_an_amendment_and_a_prose_edit_becomes_a_style_exemplar(store):
    spec = template()
    store.templates.save(spec)
    rendered = rendered_document()
    filed = rendered.text.replace("- Award attorney's fees.", "- Award attorney's fees and court costs.").replace(
        "- Award damages for lost wages.", "- Award damages for lost wages and benefits."
    )

    amendments = record_feedback(store, spec, attribute_edits(rendered, filed))

    assert [item.element_id for item in amendments] == ["relief_sought.00"]
    assert amendments[0].support == 1
    exemplars = store.feedback.style_feedback(spec.template_id, "relief_sought.02", limit=3)
    assert exemplars[0]["after"] == "- Award damages for lost wages and benefits."


def test_a_corrected_value_is_kept_against_the_slot_and_not_the_template(store):
    """A wrong value is an intake defect, so it is counted, not folded into wording."""
    spec = template()
    store.templates.save(spec)
    rendered = rendered_document()
    filed = rendered.text.replace("June 30, 2026", "July 31, 2026")

    amendments = record_feedback(store, spec, attribute_edits(rendered, filed))

    assert amendments == [], "correcting a value must not propose a template amendment"
    corrections = store.feedback.slot_corrections(spec.template_id)
    assert [row["element_id"] for row in corrections] == ["relief_sought.01"]
    assert corrections[0]["corrections"] == 1
    assert corrections[0]["after"] == "- Declare the dismissal of July 31, 2026 void."


def test_a_slot_corrected_on_every_document_is_counted_as_one_intake_defect(store):
    spec = template()
    store.templates.save(spec)
    rendered = rendered_document()
    filed = rendered.text.replace("June 30, 2026", "July 31, 2026")

    for _ in range(3):
        record_feedback(store, spec, attribute_edits(rendered, filed))

    corrections = store.feedback.slot_corrections(spec.template_id)
    assert len(corrections) == 1, "the rollup is per slot, not per edit"
    assert corrections[0]["corrections"] == 3


def test_one_lawyer_editing_once_does_not_change_the_firm_template(store):
    spec = template()
    store.templates.save(spec)
    rendered = rendered_document()
    filed = rendered.text.replace("- Award attorney's fees.", "- Award attorney's fees and court costs.")

    record_feedback(store, spec, attribute_edits(rendered, filed))

    assert promote_amendments(store, spec) is None


def test_the_same_edit_from_two_documents_earns_a_new_draft_version(store):
    spec = template()
    store.templates.save(spec)
    rendered = rendered_document()
    filed = rendered.text.replace("- Award attorney's fees.", "- Award attorney's fees and court costs.")

    for _ in range(PROMOTION_THRESHOLD):
        record_feedback(store, spec, attribute_edits(rendered, filed))

    promoted = promote_amendments(store, spec)

    assert promoted is not None
    assert promoted.template_id == "dps-v2"
    assert promoted.status == "draft", "a promoted amendment still needs human approval"
    assert promoted.parent_version == 1
    amended = next(block for _, block in promoted.blocks() if block.element_id == "relief_sought.00")
    assert amended.text == "- Award attorney's fees and court costs."
    assert amended.needs_review is True
    assert store.templates.get("dps-v1").sections[0].content[0].text == "- Award attorney's fees."
