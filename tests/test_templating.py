"""Presence, learn-time QA and the line matcher."""

from __future__ import annotations

from lps.induction import MAJORITY_SUPPORT
from lps.parsing import parse_markdown
from lps.schemas import FixedSpan, SectionSpec, SlotLine, Support, Template
from lps.templating import LineMatcher, run_template_qa
from lps.templating.blocks import presence


def fixed(element_id: str, text: str, count: int, total: int = 5, **kwargs) -> FixedSpan:
    return FixedSpan(
        element_id=element_id, text=text, support=Support(count=count, total=total),
        presence=presence(count, total), **kwargs,
    )


def template_of(*blocks) -> Template:
    return Template(
        template_id="t-v1",
        doc_type="dps",
        version=1,
        sections=[
            SectionSpec(
                section_id="factual_background",
                canonical_title="FACTUAL BACKGROUND",
                presence="required",
                support=Support(count=5, total=5),
                order_index=0,
                content=list(blocks),
            )
        ],
    )


def test_presence_follows_majority_support():
    assert presence(5, 5) == "required"
    assert presence(3, 5) == "required"
    assert presence(2, 5) == "optional"
    assert presence(1, 5) == "optional"
    assert MAJORITY_SUPPORT == 0.5


def test_qa_replaces_wording_no_document_contains_with_an_observed_variant(sample_text):
    block = fixed("factual_background.00", "2. **Dismissal Circumstances**", 3)
    block.variants = ["2. **Dismissal Circumstances**", "2. **Dismissal Notice**"]
    template = template_of(block)
    docs = [
        parse_markdown(
            sample_text.replace("1. **Employment Relationship**", "2. **Dismissal Notice**"), f"d{i}", "dps"
        )
        for i in range(3)
    ]

    report = run_template_qa(template, docs)

    assert block.text == "2. **Dismissal Notice**"
    assert any("observed variant" in issue.message for issue in report.corrections())


def test_qa_corrects_support_and_demotes_presence_with_it(sample_text, sample_doc):
    block = fixed("factual_background.00", "1. **Employment Relationship**", 3, total=3)
    template = template_of(block)
    docs = [sample_doc] + [
        parse_markdown(
            sample_text.replace("1. **Employment Relationship**", "1. **Something Else**"), f"d{i}", "dps"
        )
        for i in (2, 3)
    ]

    report = run_template_qa(template, docs)

    assert block.support.count == 1
    assert block.presence == "optional"
    assert any("Support corrected to 1/3" in issue.message for issue in report.corrections())


def test_qa_unlocks_a_locked_span_that_is_not_in_every_document(sample_text, sample_doc):
    block = fixed("factual_background.00", "1. **Employment Relationship**", 1, total=2, protection="locked")
    template = template_of(block)
    docs = [
        sample_doc,
        parse_markdown(sample_text.replace("1. **Employment Relationship**", "1. **Other**"), "d2", "dps"),
    ]

    run_template_qa(template, docs)

    assert block.protection == "preferred"
    assert block.needs_review is True


def test_qa_flags_unsourced_text_instead_of_trusting_it(sample_doc):
    block = fixed("factual_background.00", "Text nobody wrote.", 5)
    template = template_of(block)

    report = run_template_qa(template, [sample_doc])

    assert block.needs_review is True
    assert block.protection == "preferred"
    assert any("does not appear in any source document" in issue.message for issue in report.warnings())


def test_coverage_is_the_share_of_source_lines_the_template_reproduces(sample_doc):
    lines = [line.text for section in sample_doc.sections for line in section.lines]
    template = template_of(fixed("factual_background.00", lines[0], 1, total=1))

    report = run_template_qa(template, [sample_doc])

    assert report.coverage[sample_doc.doc_id] == 1 / len(lines)
    assert report.generated_share[sample_doc.doc_id] == 1 - 1 / len(lines)


def test_a_figure_the_document_derives_leaves_the_intake_form():
    from lps.schemas import SectionSpec, VariableSpec
    from lps.templating.derived import mark_computed

    damages = SectionSpec(
        section_id="damages_claimed", canonical_title="DAMAGES CLAIMED", presence="required",
        support=Support(count=3, total=3), order_index=0,
        content=[
            SlotLine(
                element_id="d.00", pattern="- Penalties: {penalty}", variables=["penalty"],
                support=Support(count=3, total=3),
            ),
            SlotLine(
                element_id="d.01", pattern="**TOTAL DAMAGES CLAIMED: {total}**", variables=["total"],
                support=Support(count=3, total=3), computes="total",
            ),
        ],
    )
    relief = SectionSpec(
        section_id="relief_sought", canonical_title="RELIEF SOUGHT", presence="required",
        support=Support(count=3, total=3), order_index=1,
        content=[
            SlotLine(
                element_id="r.00", pattern="- Award damages of {total}.", variables=["total"],
                support=Support(count=3, total=3),
            )
        ],
    )
    variables = {
        "penalty": VariableSpec(name="penalty", type="money"),
        "total": VariableSpec(name="total", type="money"),
    }

    assert mark_computed([damages, relief], variables) == ["total"]
    assert variables["total"].computed is True
    assert variables["penalty"].computed is False, "an itemised amount is still typed by a lawyer"


def test_a_figure_stated_before_the_arithmetic_stays_an_intake_field():
    """Nothing has been added up yet at that point, so it has to be supplied."""
    from lps.schemas import SectionSpec, VariableSpec
    from lps.templating.derived import mark_computed

    background = SectionSpec(
        section_id="factual_background", canonical_title="FACTUAL BACKGROUND", presence="required",
        support=Support(count=3, total=3), order_index=0,
        content=[
            SlotLine(
                element_id="f.00", pattern="- Damages of {total} are claimed below.", variables=["total"],
                support=Support(count=3, total=3),
            )
        ],
    )
    damages = SectionSpec(
        section_id="damages_claimed", canonical_title="DAMAGES CLAIMED", presence="required",
        support=Support(count=3, total=3), order_index=1,
        content=[
            SlotLine(
                element_id="d.00", pattern="**TOTAL: {total}**", variables=["total"],
                support=Support(count=3, total=3), computes="total",
            )
        ],
    )
    variables = {"total": VariableSpec(name="total", type="money")}

    assert mark_computed([background, damages], variables) == []
    assert variables["total"].computed is False


def test_matcher_extracts_the_values_a_document_put_in_a_slot():
    template = template_of(
        SlotLine(
            element_id="factual_background.01",
            pattern="- On {notice_date}, Defendant delivered a notice effective {termination_date}.",
            variables=["notice_date", "termination_date"],
            support=Support(count=5, total=5),
        )
    )
    match = LineMatcher(template).match(
        "- On February 1, 2024, Defendant delivered a notice effective February 28, 2024."
    )

    assert match.kind == "slot"
    assert match.values == {"notice_date": "February 1, 2024", "termination_date": "February 28, 2024"}


def test_matcher_accepts_a_fixed_span_variant_as_a_match():
    block = fixed("factual_background.00", "2. **Dismissal Notice**", 3)
    block.variants = ["2. **Dismissal Notice**", "2. **Dismissal Circumstances**"]

    matcher = LineMatcher(template_of(block))

    assert matcher.match("2. **Dismissal Circumstances**").kind == "fixed"
    assert matcher.match("2. **Something Else**").kind == "none"
