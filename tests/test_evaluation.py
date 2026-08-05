"""The evaluation harness itself: does it measure, and does it catch defects?"""

from __future__ import annotations

import pytest

from lps.evaluation import SUITE, evaluate_doc_type, measure, run_suite
from lps.evaluation.runner import complete_facts
from lps.pipeline import generate
from lps.storage import NullCache

RATIOS = ("line_recall", "slot_recall", "intake_sufficiency", "type_conformance", "citation_recall")


@pytest.fixture(scope="module")
def dps_generated(dps, config, tmp_path_factory):
    """The clean document the corruption tests then damage."""
    from lps.storage import Store

    store = Store(tmp_path_factory.mktemp("eval") / "eval.db")
    try:
        store.templates.save(dps.template)
        result = generate(dps.template, dps.facts, config=config, store=store, cache=NullCache())
        assert result.validation.blockers() == []
        return result
    finally:
        store.close()


def test_a_document_the_template_was_learned_from_scores_high(dps):
    result = measure(dps.template, dps.docs[0])

    assert 0.0 <= result.line_recall <= 1.0
    assert result.line_recall > 0.3, "a document in the corpus should be largely reproducible"
    assert result.citation_recall == 1.0, "its statutes are by definition in the whitelist"


def test_an_unrelated_document_scores_far_lower_than_a_related_one(dps, cfd):
    """A claim for damages measured against the dismissal protection template."""
    unrelated = measure(dps.template, cfd.docs[0])
    related = measure(dps.template, dps.docs[0])

    assert unrelated.line_recall < related.line_recall / 2
    assert unrelated.citation_recall < 0.5, "it cites statutes the dismissal corpus never used"
    assert unrelated.unfilled, "the dismissal intake cannot be filled from a damages filing"


def test_every_metric_is_a_ratio(dps):
    result = measure(dps.template, dps.docs[-1])
    assert all(0.0 <= getattr(result, name) <= 1.0 for name in RATIOS)


def test_the_corruption_suite_catches_every_defect_it_seeds(dps, dps_generated):
    results = run_suite(dps.template, dps.facts, dps_generated.rendered)

    assert results, "some corruptions must apply to this document type"
    undetected = [item.name for item in results if not item.detected]
    assert undetected == []


def test_each_corruption_is_caught_by_the_check_that_owns_it(dps, dps_generated):
    """Something firing is not the claim. The check responsible has to be the one that fires."""
    for item in run_suite(dps.template, dps.facts, dps_generated.rendered):
        assert item.detected, (
            f"{item.name} should be caught by '{item.expected_check}', "
            f"but that check passed. What did report: {item.message}"
        )
        assert item.severity, f"{item.expected_check} reported {item.name} with no severity"


def test_a_corruption_that_does_not_apply_is_skipped_rather_than_faked(dps, dps_generated):
    """The dismissal suit itemises no damages, so the subtotal corruptions cannot run."""
    names = {item.name for item in run_suite(dps.template, dps.facts, dps_generated.rendered)}

    assert "subtotal_tampered" not in names
    assert "dates_reversed" in names
    assert len(names) < len(SUITE)


def test_the_report_covers_holdouts_and_corruptions_without_touching_the_real_database(config, dps):
    report = evaluate_doc_type("dps", dps.facts, config=config, cache=NullCache())

    assert len(report.holdouts) == len(dps.docs)
    assert report.detection_rate == 1.0
    assert report.missed == []
    assert report.as_dict()["means"]["line_recall"] > 0.0
    assert report.notes == [], "the example intake names this template's variables"


def test_an_intake_that_names_nothing_is_completed_from_the_corpus(dps):
    """Variable names come from the synthesiser, so an intake can miss all of them."""
    unnamed = dps.facts.model_copy(update={"values": {}})

    completed, borrowed = complete_facts(dps.template, unnamed)

    assert borrowed == sorted(borrowed), "reported for a human to read"
    assert borrowed, "the corpus supplies observed values for these variables"
    assert all(completed.get(name) for name in borrowed)
    assert unnamed.values == {}, "the lawyer's own intake is not mutated"


def test_a_completed_intake_still_lets_the_corruption_suite_run(config, dps):
    """The failure this fixes: a blocked clean document skipped the whole suite."""
    unnamed = dps.facts.model_copy(update={"values": {}})

    report = evaluate_doc_type("dps", unnamed, config=config, cache=NullCache())

    assert report.notes, "borrowing values is a caveat worth reporting"
    assert report.corruptions, "the suite must run rather than be skipped"
    assert report.missed == []
