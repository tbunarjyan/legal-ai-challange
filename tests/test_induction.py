"""Masking, grouping, variant merging and the learned list shapes."""

from __future__ import annotations

from lps.induction import build_mask_map, fit, induce, mask_line, merge_variants
from lps.induction.runner import list_shapes
from lps.parsing import parse_markdown
from lps.schemas import DocAnnotation

TEMPLATE_DOC = """# CLAIM

## PLAINTIFF
**Name:** {name}

## DAMAGES CLAIMED
{items}
"""


def make_doc(doc_id: str, name: str, items: list[str]):
    text = TEMPLATE_DOC.format(name=name, items="\n".join(items))
    return parse_markdown(text, doc_id=doc_id, doc_type="cfd")


def test_money_mask_leaves_sentence_punctuation_in_the_pattern():
    masked, values = mask_line("- Plaintiff's monthly gross salary was €6,500.", [])
    assert masked == "- Plaintiff's monthly gross salary was {money_1}."
    assert values == {"money_1": "€6,500"}


def test_dates_are_masked_and_statutes_are_not():
    masked, values = mask_line("- Dismissal of February 28, 2024 violates § 1 KSchG.", [])
    assert masked == "- Dismissal of {date_1} violates § 1 KSchG."
    assert values["date_1"] == "February 28, 2024"


def test_statute_numbers_are_not_read_as_amounts_or_dates():
    masked, _ = mask_line("- Insufficient notice period (should be 4 months per § 622 BGB).", [])
    assert "§ 622 BGB" in masked


def test_party_values_are_masked_longest_first():
    doc = make_doc("d1", "Maria Schmidt", ["- Maria Schmidt was employed by the firm."])
    mask_map = build_mask_map(doc)
    masked, values = mask_line("- Maria Schmidt was employed by the firm.", mask_map)
    assert masked == "- {plaintiff_name} was employed by the firm."
    assert values["plaintiff_name"] == "Maria Schmidt"


def test_lines_that_differ_only_in_values_become_one_group():
    docs = [
        make_doc("d1", "A Ltd", ["- Client penalty payments: €120,000"]),
        make_doc("d2", "B Ltd", ["- Client penalty payments: €85,000"]),
    ]
    induction = induce(docs, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in docs})
    damages = next(cluster for cluster in induction.clusters if cluster.section_id == "damages_claimed")
    assert len(damages.groups) == 1
    assert damages.groups[0].support == 2
    assert damages.groups[0].placeholders == ["money_1"]


def test_variant_merging_only_touches_slot_bearing_lines():
    """Two phrasings of the same slot line merge; two different fixed lines do not."""
    docs = [
        make_doc("d1", "A Ltd", ["- Award interest from March 1, 2024.", "- Costs to be borne by Defendant."]),
        make_doc("d2", "B Ltd", ["- Award interest as of March 1, 2024.", "- Each party bears its own costs."]),
    ]
    induction = induce(docs, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in docs})
    damages = next(cluster for cluster in induction.clusters if cluster.section_id == "damages_claimed")

    merged = [group for group in damages.groups if group.support == 2]
    assert len(merged) == 1, "the two interest lines are one element with two variants"
    assert len(merged[0].variants()) == 2
    assert sum(1 for group in damages.groups if group.support == 1) == 2, "the costs lines stay separate"


def test_list_shapes_need_unanimity():
    agreeing = [
        make_doc("d1", "A Ltd", ["- A. Contract", "- B. Invoice"]),
        make_doc("d2", "B Ltd", ["- A. Contract", "- B. Invoice"]),
    ]
    induction = induce(agreeing, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in agreeing})
    shapes = {shape.id: shape.count for shape in list_shapes(induction.clusters)}
    assert shapes["damages_claimed_lettered_items"] == 2

    disagreeing = [
        make_doc("d1", "A Ltd", ["- A. Contract", "- B. Invoice"]),
        make_doc("d2", "B Ltd", ["- A. Contract"]),
    ]
    induction = induce(disagreeing, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in disagreeing})
    assert not list_shapes(induction.clusters), "documents disagree, so no length is claimed"


def test_merge_variants_is_idempotent():
    docs = [
        make_doc("d1", "A Ltd", ["- Award interest from March 1, 2024."]),
        make_doc("d2", "B Ltd", ["- Award interest as of March 1, 2024."]),
    ]
    induction = induce(docs, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in docs})
    damages = next(cluster for cluster in induction.clusters if cluster.section_id == "damages_claimed")
    before = len(damages.groups)
    space = fit(group.masked for cluster in induction.clusters for group in cluster.groups)
    merge_variants(damages, space)
    assert len(damages.groups) == before
