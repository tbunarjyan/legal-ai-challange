"""Rendering: spacing, computed amounts, optional clauses and missing drafts."""

from __future__ import annotations

import pytest

from lps.rendering import DEGRADED_MARKER, evaluate_condition, render
from lps.schemas import (
    CaseFacts,
    DraftedSpan,
    FixedSpan,
    GeneratedSpan,
    SectionSpec,
    SlotLine,
    StyleProfile,
    Support,
    Template,
    VariableSpec,
)

FULL = Support(count=3, total=3)
MINORITY = Support(count=1, total=3)


def fixed(element_id: str, text: str, **kwargs) -> FixedSpan:
    return FixedSpan(element_id=element_id, text=text, support=FULL, **kwargs)


def slot(element_id: str, pattern: str, variables: list[str], **kwargs) -> SlotLine:
    return SlotLine(
        element_id=element_id, pattern=pattern, variables=variables, support=FULL, **kwargs
    )


def gap(element_id: str) -> GeneratedSpan:
    return GeneratedSpan(element_id=element_id, instruction="Write it.", support=FULL)


def template_of(*blocks, variables: dict[str, VariableSpec] | None = None, **section) -> Template:
    return Template(
        template_id="t-v1",
        doc_type="cfd",
        version=1,
        variables=variables or {},
        style=StyleProfile(document_title="CLAIM FOR DAMAGES", header_fields=["case_no"], labels={"case_no": "Case No."}),
        sections=[
            SectionSpec(
                section_id=section.get("section_id", "damages_claimed"),
                canonical_title=section.get("title", "DAMAGES CLAIMED"),
                presence="required",
                support=FULL,
                order_index=0,
                content=list(blocks),
            )
        ],
    )


def money(name: str) -> VariableSpec:
    return VariableSpec(name=name, type="money")


def computed(name: str) -> VariableSpec:
    return VariableSpec(name=name, type="money", required=False, computed=True)


def test_bullets_stay_with_the_heading_above_them_and_paragraphs_get_a_blank_line():
    template = template_of(
        fixed("d.00", "1. **Direct Damages:**"),
        slot("d.01", "- Client penalty payments: {penalty}", ["penalty"]),
        slot("d.02", "- Lost charter contracts: {charter}", ["charter"]),
        fixed("d.03", "The Plaintiff requests the following."),
    )
    facts = CaseFacts(doc_type="cfd", values={"penalty": "€120,000", "charter": "€85,000"})

    body = render(template, facts).text.splitlines()

    assert body[body.index("1. **Direct Damages:**") + 1].startswith("- Client penalty")
    assert body[body.index("- Lost charter contracts: €85,000") + 1] == ""


def test_party_fields_run_together_with_a_markdown_line_break():
    template = template_of(
        slot("p.00", "**Name:** {name}", ["name"]),
        slot("p.01", "**Address:** {address}", ["address"]),
        section_id="plaintiff",
        title="PLAINTIFF",
    )
    facts = CaseFacts(doc_type="cfd", values={"name": "Nordwerft GmbH", "address": "Hamburg"})

    body = render(template, facts).text

    assert "**Name:** Nordwerft GmbH  \n**Address:** Hamburg" in body


def test_subtotals_and_the_total_are_computed_from_the_items():
    template = template_of(
        slot("d.01", "- Client penalty payments: {penalty}", ["penalty"]),
        slot("d.02", "- Lost charter contracts: {charter}", ["charter"]),
        slot("d.03", "- **Subtotal: {subtotal_amount}**", ["subtotal_amount"], computes="subtotal"),
        slot("d.04", "- Legal and expert fees: {fees}", ["fees"]),
        slot("d.05", "- **Subtotal: {subtotal_amount_2}**", ["subtotal_amount_2"], computes="subtotal"),
        slot("d.06", "**TOTAL DAMAGES CLAIMED: {total}**", ["total"], computes="total"),
        variables={
            "penalty": money("penalty"),
            "charter": money("charter"),
            "fees": money("fees"),
            "subtotal_amount": computed("subtotal_amount"),
            "subtotal_amount_2": computed("subtotal_amount_2"),
            "total": computed("total"),
        },
    )
    facts = CaseFacts(
        doc_type="cfd", values={"penalty": "€120,000", "charter": "€85,000", "fees": "€20,000"}
    )

    rendered = render(template, facts)

    assert "- **Subtotal: €205,000**" in rendered.text
    assert "- **Subtotal: €20,000**" in rendered.text
    assert "**TOTAL DAMAGES CLAIMED: €225,000**" in rendered.text
    assert rendered.computed["subtotal_amount"] == "€205,000"


def test_an_amount_stated_in_another_section_is_not_a_damages_item():
    template = Template(
        template_id="t-v1",
        doc_type="cfd",
        version=1,
        variables={"contract_value": money("contract_value"), "penalty": money("penalty"),
                   "subtotal_amount": computed("subtotal_amount")},
        sections=[
            SectionSpec(
                section_id="factual_background", canonical_title="FACTUAL BACKGROUND", presence="required",
                support=FULL, order_index=0,
                content=[slot("f.00", "- Contract value: {contract_value}", ["contract_value"])],
            ),
            SectionSpec(
                section_id="damages_claimed", canonical_title="DAMAGES CLAIMED", presence="required",
                support=FULL, order_index=1,
                content=[
                    slot("d.00", "- Client penalty payments: {penalty}", ["penalty"]),
                    slot("d.01", "- **Subtotal: {subtotal_amount}**", ["subtotal_amount"], computes="subtotal"),
                ],
            ),
        ],
    )
    facts = CaseFacts(doc_type="cfd", values={"contract_value": "€2,400,000", "penalty": "€120,000"})

    assert "- **Subtotal: €120,000**" in render(template, facts).text


def test_a_total_restated_later_reuses_the_figure_the_document_computed():
    """The relief sought states the claim amount the damages section added up."""
    template = Template(
        template_id="t-v1",
        doc_type="cfd",
        version=1,
        variables={"penalty": money("penalty"), "total": computed("total")},
        sections=[
            SectionSpec(
                section_id="damages_claimed", canonical_title="DAMAGES CLAIMED", presence="required",
                support=FULL, order_index=0,
                content=[
                    slot("d.00", "- Client penalty payments: {penalty}", ["penalty"]),
                    slot("d.01", "**TOTAL DAMAGES CLAIMED: {total}**", ["total"], computes="total"),
                ],
            ),
            SectionSpec(
                section_id="relief_sought", canonical_title="RELIEF SOUGHT", presence="required",
                support=FULL, order_index=1,
                content=[slot("r.00", "- Award compensatory damages of {total}.", ["total"])],
            ),
        ],
    )
    facts = CaseFacts(doc_type="cfd", values={"penalty": "€120,000"})

    body = render(template, facts).text

    assert "**TOTAL DAMAGES CLAIMED: €120,000**" in body
    assert "- Award compensatory damages of €120,000." in body


def test_a_slot_line_with_no_values_is_dropped_rather_than_rendered_empty():
    template = template_of(slot("d.01", "- Emergency solution costs: {emergency}", ["emergency"]))

    rendered = render(template, CaseFacts(doc_type="cfd"))

    assert "Emergency" not in rendered.text
    assert "{emergency}" not in rendered.text


def test_a_missing_value_stays_visible_when_the_line_has_others():
    template = template_of(slot("d.01", "- From {start} to {end}", ["start", "end"]))

    rendered = render(template, CaseFacts(doc_type="cfd", values={"start": "March 1, 2025"}))

    assert "- From March 1, 2025 to {end}" in rendered.text


def test_optional_blocks_are_left_out_unless_the_case_asks_for_them():
    minority = fixed("d.02", "- Grant such other relief as the Court deems just.", presence="optional")
    minority.support = MINORITY
    template = template_of(fixed("d.00", "1. **Direct Damages:**"), minority)
    facts = CaseFacts(doc_type="cfd")

    assert "Grant such other relief" not in render(template, facts).text
    assert "Grant such other relief" in render(template, facts, included_optional={"d.02"}).text


def test_excluded_blocks_are_dropped():
    template = template_of(fixed("d.00", "1. **Direct Damages:**"))

    assert "Direct Damages" not in render(template, CaseFacts(doc_type="cfd"), excluded_blocks={"d.00"}).text


def test_an_empty_draft_is_a_gap_with_nothing_to_add_and_a_missing_one_is_a_failure():
    template = template_of(gap("d.00"), gap("d.01"))
    facts = CaseFacts(doc_type="cfd")

    rendered = render(template, facts, {"d.00": DraftedSpan(element_id="d.00", text="  ")})

    assert DEGRADED_MARKER in rendered.text
    assert rendered.degraded == ["d.01"]


def test_provenance_maps_every_rendered_line_back_to_its_element():
    template = template_of(
        fixed("d.00", "1. **Direct Damages:**"),
        slot("d.01", "- Client penalty payments: {penalty}", ["penalty"]),
    )
    facts = CaseFacts(doc_type="cfd", values={"case_no": "CFD-1", "penalty": "€120,000"})

    rendered = render(template, facts)
    lines = rendered.text.splitlines()
    penalty_line = lines.index("- Client penalty payments: €120,000") + 1

    entry = rendered.element_at(penalty_line)
    assert entry is not None
    assert (entry.element_id, entry.kind, entry.section_id) == ("d.01", "slot_line", "damages_claimed")
    assert rendered.lines_of("damages_claimed") == ["1. **Direct Damages:**", "- Client penalty payments: €120,000"]


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (None, True),
        ('subject == "goods"', True),
        ('subject == "services"', False),
        ('subject != "services"', True),
        ('subject in ["goods", "works"]', True),
        ('subject in ["services"]', False),
    ],
)
def test_conditions_use_a_fixed_grammar(condition, expected):
    facts = CaseFacts(doc_type="cfd", values={"subject": "goods"})
    assert evaluate_condition(condition, facts) is expected


def test_an_unsupported_condition_is_refused_rather_than_guessed():
    with pytest.raises(ValueError):
        evaluate_condition("subject like goods", CaseFacts(doc_type="cfd"))
