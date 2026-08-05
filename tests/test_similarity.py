"""Measuring how alike two lines are, and what that licenses the variant pass to merge.

The point of fitting a vector space to the corpus is not that it scores higher, it
is that it separates: the merges the documents support have to land above the ones
they do not, with room to put a threshold between them. These tests state that
separation on the corpus's own lines, then state which merges follow from it.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from itertools import combinations

import pytest
import typer

from lps.cli.commands.calibrate import _steps
from lps.config import load_config
from lps.evaluation.calibration import DEFAULT_STEPS, Point, Sweep
from lps.induction import (
    VARIANT_SIMILARITY,
    LineGroup,
    SectionCluster,
    align_sections,
    build_mask_map,
    fit,
    group_lines,
    induce,
    merge_variants,
    tokens,
)
from lps.induction.types import PLACEHOLDER
from lps.parsing import load_doc_type
from lps.pipeline import learn
from lps.schemas import DocAnnotation, SlotLine
from lps.storage import NullCache
from lps.templating.builder import require_substituted
from lps.schemas import SectionSpec, Support, VariableSpec

# Two ways one firm asks to be paid for the period after a dismissal, and one
# request that has nothing to do with either.
SALARY = "- Payment of salary and benefits from {date_1}, until reinstatement."
BACK_PAY = "- Award back pay from {date_1}, until actual reinstatement."
VOID = "- Declare the dismissal of {date_1}, null and void."


def space_of(doc_type: str):
    """The vector space as the induction layer fits it, on a real corpus."""
    config = load_config(provider="fake")
    docs = load_doc_type(config.corpus_dir, doc_type)
    annotations = {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in docs}
    mask_maps = {doc.doc_id: build_mask_map(doc) for doc in docs}
    clusters = align_sections(docs, annotations)
    for cluster in clusters:
        group_lines(cluster, docs, mask_maps)
    return fit(group.masked for cluster in clusters for group in cluster.groups), clusters


def group(masked: str, doc_id: str, *, alternates: list[str] | None = None) -> LineGroup:
    return LineGroup(
        masked=masked,
        position=0.5,
        raw_by_doc={doc_id: masked},
        values_by_doc={doc_id: {}},
        alternates=alternates or [],
    )


def cluster_of(section_id: str, groups: list[LineGroup]) -> SectionCluster:
    cluster = SectionCluster(section_id=section_id, canonical_title=section_id)
    cluster.doc_ids = {doc_id for item in groups for doc_id in item.raw_by_doc}
    cluster.groups = groups
    return cluster


# --- what the space measures ------------------------------------------------


def test_a_word_in_every_line_weighs_less_than_a_word_in_one():
    space = fit(
        [
            "the plaintiff requests reinstatement",
            "the plaintiff requests severance",
            "the plaintiff requests costs",
        ]
    )
    assert space.weight("plaintiff") < space.weight("reinstatement")


def test_a_word_the_corpus_never_showed_weighs_most():
    """Fitting happens on the batch; matching later reads filings it never saw."""
    space = fit(["the plaintiff requests reinstatement"])
    assert space.weight("estoppel") > space.weight("plaintiff")


def test_word_order_survives_as_pairs():
    """A bag of words alone cannot tell these apart, and adjacent pairs can."""
    space = fit(["defendant owes plaintiff", "plaintiff owes defendant"])
    assert space.cosine("defendant owes plaintiff", "plaintiff owes defendant") < 1.0


def test_a_line_is_identical_to_itself():
    space = fit([SALARY, BACK_PAY])
    assert space.cosine(SALARY, SALARY) == pytest.approx(1.0)


def test_a_placeholder_is_one_token_rather_than_a_word():
    """`{date_1}` must not match the word "date" in prose."""
    assert "{date_1}" in tokens(SALARY)
    assert "date" not in tokens(SALARY)


def test_an_empty_line_is_like_nothing():
    space = fit([SALARY])
    assert space.cosine("", SALARY) == 0.0


# --- the separation the threshold rests on ----------------------------------


def test_two_phrasings_of_one_request_beat_two_different_requests():
    space, _ = space_of("dps")
    same = space.cosine(SALARY, BACK_PAY)
    different = space.cosine(VOID, BACK_PAY)

    assert same > different
    assert different < 0.15 < same, "there is somewhere to put a threshold"


# The inversion that decided the measure, on lines the corpus really contains. The
# first two are the severance request written two ways; the third asks for something
# else entirely, and shares "reinstatement" and a sentence shape with the first.
SEVERANCE = "- Severance payment of {money_1} (3 years' salary) if reinstatement impossible."
IF_REFUSED = (
    "- If reinstatement is not feasible, award severance compensation of {money_1} (6 months' salary)."
)
BACK_PAY_UNTIL = "- Award back pay from {date_1}, until actual reinstatement."


def test_counting_characters_puts_them_the_wrong_way_round():
    """Why the measure was changed rather than the threshold retuned."""
    same = SequenceMatcher(None, SEVERANCE, IF_REFUSED).ratio()
    different = SequenceMatcher(None, SEVERANCE, BACK_PAY_UNTIL).ratio()

    assert different > same, "the pair that means something else scores higher"


def test_the_fitted_space_ranks_the_pair_characters_get_wrong():
    space, _ = space_of("dps")

    same = space.cosine(SEVERANCE, IF_REFUSED)
    different = space.cosine(SEVERANCE, BACK_PAY_UNTIL)

    assert same > different
    assert different < 0.05, "sharing 'reinstatement' is not enough to look alike"


# The eleven slot-bearing clauses of the dismissal corpus's relief sections are four
# requests worded three ways each, read by hand. Every pair within a request is a
# merge the documents support; every pair across two is a merge that would lose a
# request. This is the whole labelled population the measure was chosen on, and the
# numbers quoted in docs/architecture.md are these.
REQUESTS = {
    "reinstatement": (
        "- Reinstatement to {plaintiff_position} position with full authority.",
        "- Order for immediate reinstatement to {plaintiff_position} position.",
    ),
    "void": (
        "- Declare the dismissal of {date_1}, null and void.",
        "- Declare the dismissal of {date_1}, legally invalid and void.",
        "- Declaration that the dismissal of {date_1}, is invalid.",
    ),
    "salary": (
        "- Payment of salary and benefits from {date_1}, until reinstatement.",
        "- Award continued salary payments from {date_1}, until reinstatement.",
        "- Award back pay from {date_1}, until actual reinstatement.",
    ),
    "severance": (
        "- Severance payment of {money_1} (3 years' salary) if reinstatement impossible.",
        "- If reinstatement is not feasible, award severance compensation of {money_1} (6 months' salary).",
        "- Award severance compensation of {money_1} (6 months' salary).",
    ),
}


def labelled_pairs():
    """Every pair of relief clauses, and whether merging it is right."""
    clauses = [(name, line) for name, lines in REQUESTS.items() for line in lines]
    return [
        (left, right, left_name == right_name)
        for (left_name, left), (right_name, right) in combinations(clauses, 2)
    ]


def test_the_corpus_holds_the_clauses_these_claims_are_made_about():
    """The labelling above is of real lines, not of lines written for the test."""
    _, clusters = space_of("dps")
    induced = {
        group.masked
        for cluster in clusters
        if cluster.section_id == "relief_sought"
        for group in cluster.groups
        if PLACEHOLDER.search(group.masked)
    }
    expected = {line for lines in REQUESTS.values() for line in lines}

    assert induced == expected


def test_the_fitted_space_puts_every_wrong_merge_below_every_right_one():
    space, _ = space_of("dps")
    pairs = labelled_pairs()

    right = [space.cosine(left, right) for left, right, same in pairs if same]
    wrong = [space.cosine(left, right) for left, right, same in pairs if not same]

    assert len(right) == 10 and len(wrong) == 45
    assert max(wrong) < min(right), "so a threshold between them separates the two"


def test_counting_characters_leaves_nowhere_to_put_a_threshold():
    """The same population by character ratio, which is what this replaced."""
    pairs = labelled_pairs()

    right = [SequenceMatcher(None, left, right).ratio() for left, right, same in pairs if same]
    wrong = [SequenceMatcher(None, left, right).ratio() for left, right, same in pairs if not same]

    assert max(wrong) > min(right), "the ranges overlap, whatever threshold is chosen"


def test_the_shipped_threshold_admits_no_wrong_merge_here():
    """It is above the separation rather than inside it, and costs true merges for that."""
    space, _ = space_of("dps")
    pairs = labelled_pairs()

    admitted = [(left, right, same) for left, right, same in pairs if space.cosine(left, right) >= VARIANT_SIMILARITY]

    assert admitted, "it is not so high that nothing merges at all"
    assert all(same for _, _, same in admitted)
    assert len(admitted) < 10, "and not so low that it catches every right merge either"


# --- what the variant pass does with it -------------------------------------


def test_two_phrasings_of_one_clause_become_one_element_with_both_kept():
    space, _ = space_of("dps")
    cluster = cluster_of("relief_sought", [group(SALARY, "d1"), group(BACK_PAY, "d2")])

    merge_variants(cluster, space, threshold=0.15)

    assert len(cluster.groups) == 1
    assert cluster.groups[0].alternates == [BACK_PAY], "the phrasing that lost is kept"


def test_two_different_requests_stay_two_elements():
    space, _ = space_of("dps")
    cluster = cluster_of("relief_sought", [group(VOID, "d1"), group(BACK_PAY, "d2")])

    merge_variants(cluster, space, threshold=0.15)

    assert len(cluster.groups) == 2


def test_a_line_a_filing_writes_alongside_the_other_is_not_the_other():
    """A firm that writes both in one filing means both, however alike they read."""
    space, _ = space_of("dps")
    cluster = cluster_of("relief_sought", [group(SALARY, "d1"), group(BACK_PAY, "d1")])

    merge_variants(cluster, space, threshold=0.15)

    assert len(cluster.groups) == 2


def test_a_third_phrasing_must_match_the_ones_already_merged():
    """Complete linkage: without it a group grows by chaining one word at a time.

    These are three separate line items of a damages schedule. "Legal fees and court
    costs" shares "costs" with the first and almost nothing with the second, so the
    two rules disagree between those two scores: comparing against the
    representative alone lets it in, comparing against the whole group keeps it out.
    """
    crew = "- Additional crew and operational costs: {money_1}"
    equipment = "- Additional equipment rental costs: {money_1}"
    legal = "- Legal fees and court costs: {money_1}"
    space, _ = space_of("cfd")

    against_group = space.cosine(equipment, legal)
    against_representative = space.cosine(crew, legal)
    assert against_group < against_representative, "otherwise the rules cannot disagree"
    threshold = (against_group + against_representative) / 2

    cluster = cluster_of(
        "damages_claimed", [group(crew, "d1"), group(equipment, "d2"), group(legal, "d3")]
    )
    merge_variants(cluster, space, threshold=threshold)

    merged = next(item for item in cluster.groups if item.masked == crew)
    assert equipment in merged.alternates, "the second item still merged, wrongly, at this threshold"
    assert legal not in merged.alternates, "the third did not, which is what linkage buys"


def test_the_shipped_threshold_merges_nothing_in_a_damages_schedule():
    """The real defence against conflating line items is the threshold, not linkage.

    Recorded because it is the limit of this measure: the three items above score
    0.19 to 0.24 against each other, so anything low enough to catch a reworded
    clause elsewhere in the corpus is low enough to fold two amounts into one.
    """
    space, _ = space_of("cfd")
    items = [
        "- Additional crew and operational costs: {money_1}",
        "- Additional equipment rental costs: {money_1}",
        "- Legal fees and court costs: {money_1}",
    ]
    cluster = cluster_of(
        "damages_claimed", [group(item, f"d{index}") for index, item in enumerate(items)]
    )

    merge_variants(cluster, space, threshold=VARIANT_SIMILARITY)

    assert len(cluster.groups) == len(items)


def test_a_merged_element_is_matched_by_every_phrasing_it_learned(dps):
    """The whole point of keeping the alternates: reading a filing that used one."""
    from lps.templating import LineMatcher

    slots = [
        block
        for _, block in dps.template.blocks()
        if isinstance(block, SlotLine) and block.variants
    ]
    assert slots, "the corpus phrases at least one clause more than one way"

    matcher = LineMatcher(dps.template)
    for slot in slots:
        for variant in slot.variants:
            line = variant.replace("{", "").replace("}", "")
            assert matcher.match(line).element_id == slot.element_id


# --- the consistency the merging exposed ------------------------------------


def test_a_value_a_required_line_writes_is_required():
    """Presence needs a majority, requiredness needed unanimity, and the gap leaked.

    A value in the gap is one that a line the template always writes needs and the
    intake form never asks for, so the filing goes out with the placeholder in it.
    """
    variables = {"notice_date": VariableSpec(name="notice_date", type="date", required=False)}
    section = SectionSpec(
        section_id="documents_attached",
        canonical_title="Documents Attached",
        presence="required",
        support=Support(count=4, total=5),
        order_index=0,
        content=[
            SlotLine(
                element_id="documents_attached.02",
                pattern="- B. Dismissal Notice dated {notice_date}",
                variables=["notice_date"],
                presence="required",
                support=Support(count=4, total=5),
            )
        ],
    )

    require_substituted([section], variables)

    assert variables["notice_date"].required


def test_a_value_only_an_optional_line_writes_stays_optional():
    variables = {"bonus": VariableSpec(name="bonus", type="money", required=False)}
    section = SectionSpec(
        section_id="relief_sought",
        canonical_title="Relief Sought",
        presence="required",
        support=Support(count=5, total=5),
        order_index=0,
        content=[
            SlotLine(
                element_id="relief_sought.09",
                pattern="- Award a bonus of {bonus}",
                variables=["bonus"],
                presence="optional",
                support=Support(count=1, total=5),
            )
        ],
    )

    require_substituted([section], variables)

    assert not variables["bonus"].required


# --- reading the sweep ------------------------------------------------------


def point(threshold: float, *, recall: float, defects: int = 0, collisions: int = 0) -> Point:
    return Point(
        doc_type="dps",
        threshold=threshold,
        slot_recall=recall,
        line_recall=recall,
        type_conformance=1.0,
        collisions=[f"a.{index}" for index in range(collisions)],
        defects=[f"check {index} failed" for index in range(defects)],
    )


def test_the_sweep_prefers_the_threshold_that_breaks_least():
    sweep = Sweep(
        points=[
            point(0.20, recall=0.40, defects=2),
            point(0.30, recall=0.30),
            point(0.40, recall=0.30),
        ]
    )
    assert sweep.best() == 0.40, "fewer defects beats better recall"


def test_the_sweep_merges_as_little_as_the_recall_allows():
    sweep = Sweep(points=[point(0.30, recall=0.30), point(0.40, recall=0.30)])
    assert sweep.best() == 0.40, "same recall, so take the one that merges less"


def test_the_sweep_will_merge_more_when_it_buys_recall():
    sweep = Sweep(points=[point(0.30, recall=0.40), point(0.40, recall=0.30)])
    assert sweep.best() == 0.30


def test_a_threshold_is_unsafe_if_it_collides_on_any_document_type():
    sweep = Sweep(
        points=[
            point(0.30, recall=0.30),
            Point(doc_type="cfd", threshold=0.30, slot_recall=0.3, line_recall=0.3,
                  type_conformance=1.0, collisions=["damages_claimed.01"]),
        ]
    )
    assert not sweep.safe_at(0.30)


def test_the_command_sweeps_the_standard_steps_when_asked_for_none():
    assert set(DEFAULT_STEPS) <= set(_steps(""))
    assert _steps("   ") == _steps("")


def test_the_standard_sweep_includes_the_value_in_force():
    """Otherwise the table cannot say whether the configured threshold is any good."""
    assert VARIANT_SIMILARITY in _steps("")


def test_the_command_sorts_and_deduplicates_the_steps_it_is_given():
    assert _steps("0.4, 0.2,0.4") == (0.2, 0.4)


def test_the_command_refuses_steps_it_cannot_read():
    with pytest.raises(typer.BadParameter):
        _steps("0.2,high")


# --- the case the threshold is set by ---------------------------------------

# Three filings list the same exhibit three ways. Pairwise the wordings score 0.724,
# 0.583 and 0.369, and since a group grows only by what clears the threshold against
# every member, the whole group lives or dies on the weakest of the three. That is
# what puts the shipped threshold below 0.369 and not above it: at 0.40 the group
# loses a member, its support falls from 3 of 5 to 2 of 5, the element stops being
# required, and the rendered exhibit list goes from six items to one.
EXHIBIT = "- A. Employment Contract dated {contract_date}"
EXHIBIT_EXECUTIVE = "- A. Executive Employment Contract dated {contract_date}"
EXHIBIT_AGREEMENT = "- A. Employment Agreement dated {contract_date}"


def exhibit_line(template) -> SlotLine:
    return next(
        block
        for section, block in template.blocks()
        if section.section_id == "documents_attached"
        and isinstance(block, SlotLine)
        and "Employment" in block.pattern
    )


def test_the_weakest_pair_of_the_exhibit_group_is_what_the_threshold_clears():
    space, _ = space_of("dps")
    masked = [line.replace("{contract_date}", "{date_1}") for line in
              (EXHIBIT, EXHIBIT_EXECUTIVE, EXHIBIT_AGREEMENT)]

    weakest = min(space.cosine(left, right) for left, right in combinations(masked, 2))

    assert VARIANT_SIMILARITY < weakest < 0.40, "the shipped threshold is under it, 0.40 is over"


def test_the_exhibit_list_is_required_at_the_shipped_threshold(dps):
    exhibit = exhibit_line(dps.template)

    assert exhibit.pattern == EXHIBIT
    assert sorted(exhibit.variants) == [EXHIBIT_AGREEMENT, EXHIBIT_EXECUTIVE]
    assert exhibit.support.count == 3, "three filings, once the three wordings are one element"
    assert exhibit.presence == "required"


def test_the_exhibit_list_stops_being_written_just_above_it(dps, config, store):
    """Why the threshold is not simply raised until nothing wrong merges."""
    template = learn(
        dps.docs, config=config, store=store, cache=NullCache(), variant_threshold=0.40
    ).template
    exhibit = exhibit_line(template)

    assert exhibit.variants == [EXHIBIT_EXECUTIVE], "the third wording is refused"
    assert exhibit.support.count == 2, "so one filing stops counting towards it"
    assert exhibit.presence == "optional", "which is under the majority line"


def test_the_induction_fits_one_space_for_the_whole_batch(dps):
    """Weights come from every line the batch holds, not from one section at a time."""
    induction = induce(
        dps.docs, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in dps.docs}
    )
    merged = [
        group
        for cluster in induction.clusters
        for group in cluster.groups
        if group.alternates
    ]
    assert merged, "the corpus phrases some clause more than one way"
