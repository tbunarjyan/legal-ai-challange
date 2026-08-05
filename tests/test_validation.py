"""The deterministic checks, each on a document that passes and one that does not."""

from __future__ import annotations

import pytest

from lps.schemas import (
    CaseFacts,
    FixedSpan,
    Invariant,
    ProvenanceEntry,
    RenderedDoc,
    SectionSpec,
    SlotLine,
    StyleProfile,
    Support,
    Template,
)
from lps.validation import parse_date, parse_money, run_checks

FULL = Support(count=3, total=3)


def template_with(*invariants: Invariant, blocks=(), statutes=()) -> Template:
    return Template(
        template_id="t-v1",
        doc_type="cfd",
        version=1,
        style=StyleProfile(known_statutes=list(statutes)),
        invariants=list(invariants),
        sections=[
            SectionSpec(
                section_id="damages_claimed",
                canonical_title="DAMAGES CLAIMED",
                presence="required",
                support=FULL,
                order_index=0,
                content=list(blocks),
            )
        ],
    )


def doc(text: str, section_id: str = "damages_claimed") -> RenderedDoc:
    lines = text.splitlines()
    return RenderedDoc(
        text=text,
        provenance=[
            ProvenanceEntry(
                element_id="d.00", section_id=section_id, kind="fixed", start_line=1, end_line=len(lines)
            )
        ],
    )


def result(report, check: str):
    return next(item for item in report.results if item.check == check)


def test_locked_span_must_appear_as_its_own_line():
    locked = FixedSpan(
        element_id="d.00", text="- The dismissal lacks urgent operational necessity under § 1 KSchG.",
        protection="locked", support=FULL,
    )
    template = template_with(
        Invariant(id="locked_spans", check="locked_spans", severity="blocker", description=""), blocks=[locked]
    )
    facts = CaseFacts(doc_type="cfd")

    assert result(run_checks(template, facts, doc(locked.text)), "locked_spans").passed
    appended = f"{locked.text} (as amended)"
    assert not result(run_checks(template, facts, doc(appended)), "locked_spans").passed


def test_required_slots_catches_a_missing_value_and_an_unsubstituted_placeholder():
    template = template_with(
        Invariant(id="required_slots", check="required_slots", severity="blocker", description=""),
        blocks=[
            SlotLine(
                element_id="d.00", pattern="- Client penalty payments: {penalty}",
                variables=["penalty"], support=FULL,
            )
        ],
    )
    template.variables = {}

    clean = run_checks(template, CaseFacts(doc_type="cfd"), doc("- Client penalty payments: €120,000"))
    assert result(clean, "required_slots").passed

    leftover = run_checks(template, CaseFacts(doc_type="cfd"), doc("- Client penalty payments: {penalty}"))
    assert not result(leftover, "required_slots").passed
    assert "penalty" in result(leftover, "required_slots").message


def test_statute_whitelist_rejects_a_citation_the_corpus_never_had():
    template = template_with(
        Invariant(id="statute_whitelist", check="statute_whitelist", severity="blocker", description=""),
        statutes=["§ 280 BGB", "BGB"],
    )
    facts = CaseFacts(doc_type="cfd")

    assert result(run_checks(template, facts, doc("- Claim under § 280 BGB.")), "statute_whitelist").passed
    bad = run_checks(template, facts, doc("- Claim under § 823 ZPO."))
    assert not result(bad, "statute_whitelist").passed
    assert "§ 823 ZPO" in result(bad, "statute_whitelist").message


def test_date_order_reads_the_learned_sequence_from_the_facts():
    template = template_with(
        Invariant(
            id="date_order", check="date_order", params={"sequence": "contract_date,deadline_date"},
            severity="blocker", description="",
        )
    )
    ordered = CaseFacts(
        doc_type="cfd", values={"contract_date": "March 12, 2025", "deadline_date": "November 1, 2025"}
    )
    reversed_ = CaseFacts(
        doc_type="cfd", values={"contract_date": "November 1, 2025", "deadline_date": "March 12, 2025"}
    )

    assert result(run_checks(template, ordered, doc("")), "date_order").passed
    assert not result(run_checks(template, reversed_, doc("")), "date_order").passed


def test_money_subtotals_adds_up_items_per_section():
    template = template_with(
        Invariant(id="money_subtotals", check="money_subtotals", severity="blocker", description="")
    )
    facts = CaseFacts(doc_type="cfd")

    good = doc(
        "## DAMAGES CLAIMED\n- Penalties: €120,000\n- Charter: €85,000\n"
        "- **Subtotal: €205,000**\n**TOTAL DAMAGES CLAIMED: €205,000**\n"
    )
    assert result(run_checks(template, facts, good), "money_subtotals").passed

    bad = doc(
        "## DAMAGES CLAIMED\n- Penalties: €120,000\n- Charter: €85,000\n"
        "- **Subtotal: €150,000**\n**TOTAL DAMAGES CLAIMED: €150,000**\n"
    )
    assert not result(run_checks(template, facts, bad), "money_subtotals").passed


def test_an_amount_in_an_earlier_section_does_not_enter_the_subtotal():
    template = template_with(
        Invariant(id="money_subtotals", check="money_subtotals", severity="blocker", description="")
    )
    text = (
        "## FACTUAL BACKGROUND\n- Contract value: €2,400,000\n\n"
        "## DAMAGES CLAIMED\n- Penalties: €120,000\n- **Subtotal: €120,000**\n"
        "**TOTAL DAMAGES CLAIMED: €120,000**\n"
    )
    assert result(run_checks(template, CaseFacts(doc_type="cfd"), doc(text)), "money_subtotals").passed


def test_item_count_only_counts_its_own_section():
    template = template_with(
        Invariant(
            id="witness_list_numbered_items", check="item_count",
            params={"pattern": r"^\d+\.\s+\*\*", "expected": "2", "section": "witness_list"},
            severity="warning", description="",
        )
    )
    rendered = RenderedDoc(
        text="1. **Employment Relationship**\n1. **Klaus Weber**\n2. **Anna Müller**\n",
        provenance=[
            ProvenanceEntry(
                element_id="f.00", section_id="factual_background", kind="fixed", start_line=1, end_line=1
            ),
            ProvenanceEntry(
                element_id="w.00", section_id="witness_list", kind="generated", start_line=2, end_line=3
            ),
        ],
    )

    assert result(run_checks(template, CaseFacts(doc_type="cfd"), rendered), "item_count").passed


def test_derivation_is_a_warning_because_the_corpus_has_an_exception():
    template = template_with(
        Invariant(
            id="derivation_severance_amount", check="derivation",
            params={"target": "severance_amount", "expr": "6 * monthly_salary"},
            severity="warning", description="",
        )
    )
    matching = CaseFacts(
        doc_type="dps", values={"monthly_salary": "€6,900", "severance_amount": "€41,400"}
    )
    off = CaseFacts(doc_type="dps", values={"monthly_salary": "€6,900", "severance_amount": "€30,000"})

    assert result(run_checks(template, matching, doc("")), "derivation").passed
    report = run_checks(template, off, doc(""))
    assert not result(report, "derivation").passed
    assert report.passed, "a derivation mismatch is surfaced, not blocked"


REPETITION = Invariant(
    id="no_repeated_content", check="no_repeated_content", severity="blocker", description=""
)

EMPLOYMENT = (
    "The Plaintiff was employed by the Defendant as a Quality Assurance Engineer "
    "from March 1, 2019 until the contested dismissal on June 30, 2025."
)


def drafted(*spans: tuple[str, str]) -> RenderedDoc:
    """A document assembled from (element_id, text) pairs, each its own drafted span."""
    lines: list[str] = []
    provenance: list[ProvenanceEntry] = []
    for element_id, text in spans:
        body = text.splitlines()
        provenance.append(
            ProvenanceEntry(
                element_id=element_id, section_id="factual_background", kind="generated",
                start_line=len(lines) + 1, end_line=len(lines) + len(body),
            )
        )
        lines.extend(body)
    return RenderedDoc(text="\n".join(lines) + "\n", provenance=provenance)


def test_two_spans_saying_the_same_thing_is_a_blocker():
    template = template_with(REPETITION)
    report = run_checks(
        template, CaseFacts(doc_type="dps"), drafted(("f.01", f"- {EMPLOYMENT}"), ("f.02", f"- {EMPLOYMENT}"))
    )

    repetition = result(report, "no_repeated_content")
    assert not repetition.passed
    assert repetition.elements == ["f.02"], "the second statement is the one to redraft"
    assert not report.passed


def test_reformatting_a_repeat_does_not_hide_it():
    """The live failure this check exists for: the same fact, restyled per gap."""
    template = template_with(REPETITION)
    restyled = (
        "1. **Employment Relationship**: The Plaintiff was employed by the Defendant as "
        "**Quality Assurance Engineer** from **March 1, 2019** until the contested "
        "dismissal on **June 30, 2025**."
    )

    report = run_checks(
        template, CaseFacts(doc_type="dps"), drafted(("f.01", f"- {EMPLOYMENT}"), ("f.02", restyled))
    )

    assert not result(report, "no_repeated_content").passed


def test_a_repeat_buried_in_a_longer_paragraph_is_still_found():
    """Compared by sentence, so padding a repeat with new material does not excuse it."""
    template = template_with(REPETITION)
    padded = (
        f"{EMPLOYMENT} Her monthly gross salary was €4,850. The employment was "
        "governed by a written contract dated February 15, 2019."
    )

    report = run_checks(
        template, CaseFacts(doc_type="dps"), drafted(("f.01", f"- {EMPLOYMENT}"), ("f.02", padded))
    )

    assert not result(report, "no_repeated_content").passed


def test_restating_a_template_line_counts_as_repetition():
    template = template_with(REPETITION)
    rendered = RenderedDoc(
        text=f"- {EMPLOYMENT}\n- {EMPLOYMENT}\n",
        provenance=[
            ProvenanceEntry(
                element_id="f.00", section_id="factual_background", kind="fixed", start_line=1, end_line=1
            ),
            ProvenanceEntry(
                element_id="f.01", section_id="factual_background", kind="generated", start_line=2, end_line=2
            ),
        ],
    )

    report = run_checks(template, CaseFacts(doc_type="dps"), rendered)

    assert not result(report, "no_repeated_content").passed
    assert result(report, "no_repeated_content").elements == ["f.01"], "the template line is not at fault"


def test_distinct_passages_and_short_repeated_labels_pass():
    template = template_with(REPETITION)
    report = run_checks(
        template,
        CaseFacts(doc_type="dps"),
        drafted(
            ("f.01", f"- {EMPLOYMENT}"),
            ("f.02", "- **Position:** Quality Assurance Engineer\n- **Position:** Quality Assurance Engineer"),
            ("f.03", "- On April 2, 2025, Defendant delivered a written dismissal notice effective June 30."),
        ),
    )

    assert result(report, "no_repeated_content").passed, result(report, "no_repeated_content").message


def test_the_span_the_lawyer_pinned_is_never_the_one_blamed():
    """Pinned text is not the system's to rewrite, so the drafted twin is at fault."""
    template = template_with(REPETITION)
    facts = CaseFacts(doc_type="dps", values={"block:f.02": f"- {EMPLOYMENT}"})

    report = run_checks(template, facts, drafted(("f.01", f"- {EMPLOYMENT}"), ("f.02", f"- {EMPLOYMENT}")))

    repetition = result(report, "no_repeated_content")
    assert not repetition.passed
    assert repetition.elements == ["f.01"]


def test_an_invariant_naming_an_unknown_check_fails_loudly():
    template = template_with(
        Invariant(id="made_up", check="does_not_exist", severity="warning", description="")
    )

    report = run_checks(template, CaseFacts(doc_type="cfd"), doc(""))

    assert report.blockers(), "an unrunnable invariant must not look like a pass"


@pytest.mark.parametrize(
    ("text", "expected"),
    [("€6,500", 6500.0), ("€6,500.", 6500.0), ("€1.200.000", 1200000.0), ("no amount", None)],
)
def test_money_parsing(text, expected):
    assert parse_money(text) == expected


@pytest.mark.parametrize(
    "text", ["March 12, 2025", "12 March 2025", "2025-03-12"]
)
def test_date_parsing_accepts_the_formats_the_corpus_uses(text):
    assert parse_date(text) is not None
