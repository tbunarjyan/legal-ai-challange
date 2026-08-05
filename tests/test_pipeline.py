"""End to end on the fake provider: learn, then generate, then look at the trace."""

from __future__ import annotations

import pytest

from lps.pipeline import PipelineError, generate, learn
from lps.schemas import CaseFacts
from lps.storage import NullCache

pytestmark = pytest.mark.parametrize("doc_type", ["dps", "cfd"])


def test_learning_produces_a_draft_template_backed_by_the_corpus(learned, doc_type):
    case = learned[doc_type]
    template = case.template

    assert template.status == "draft", "a learned template is never active until a human approves it"
    assert template.learned_from == [doc.doc_id for doc in case.docs]
    assert template.sections and template.variables
    assert all(block.support.total == len(case.docs) for _, block in template.blocks())
    assert case.result.qa.mean_coverage > 0.3


def test_two_names_for_one_section_are_merged_by_role_not_by_spelling(learned, doc_type):
    """Four dismissal filings write "Witness List", one writes "Expert Witnesses".

    String similarity separates those; the annotator's role label does not. This is
    the case that justifies having an annotator agent at all.
    """
    if doc_type != "dps":
        pytest.skip("the damages filings name their sections consistently")

    section = next(
        section for section in learned["dps"].template.sections if section.section_id == "witness_list"
    )
    titles = {variant.text: variant.support.count for variant in section.title_variants}

    assert titles == {"Witness List:": 4, "Expert Witnesses:": 1}
    assert section.support.count == 5, "one section present in every document, under two names"


def test_every_learned_invariant_names_a_check_that_exists(learned, doc_type):
    from lps.validation import CHECKS

    assert all(invariant.check in CHECKS for invariant in learned[doc_type].template.invariants)


def test_the_intake_never_asks_for_a_value_the_document_computes(learned, doc_type):
    template = learned[doc_type].template
    assert not set(template.required_variables()) & set(template.computed_variables())


def test_generating_the_example_case_passes_every_check(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)
    store.templates.activate(case.template.template_id, "test")
    template = store.templates.get(case.template.template_id)

    result = generate(template, case.facts, config=config, store=store, cache=NullCache())

    assert result.validation.blockers() == []
    assert result.validation.warnings() == []
    assert result.rendered.degraded == []
    assert "{" not in result.rendered.text, "no placeholder survives into the document"


def test_the_lawyer_still_reviews_a_clean_document(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)

    result = generate(case.template, case.facts, config=config, store=store, cache=NullCache())
    stages = [row["stage"] for row in store.runs.stages(result.run_id)]

    assert stages[-1] == "AWAITING_REVIEW"
    assert result.escalated is False


def test_pinned_content_is_used_verbatim_and_kept_from_the_critic(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)

    result = generate(case.template, case.facts, config=config, store=store, cache=NullCache())
    pinned = {
        key.removeprefix("block:"): value
        for key, value in case.facts.narrative.items()
        if key.startswith("block:") and value != "omit"
    }

    assert pinned, "the example case pins at least the exhibit list"
    for element_id, text in pinned.items():
        assert result.drafts[element_id].text == text
        assert text.splitlines()[0] in result.rendered.text
    assert all(finding.element_id not in pinned for finding in result.critique.findings)


def test_an_omitted_gap_leaves_no_trace_in_the_document(learned, config, store, doc_type):
    case = learned[doc_type]
    omitted = [
        key.removeprefix("block:")
        for key, value in case.facts.narrative.items()
        if key.startswith("block:") and value == "omit"
    ]
    if not omitted:
        pytest.skip(f"the {doc_type} example omits nothing")
    store.templates.save(case.template)

    result = generate(case.template, case.facts, config=config, store=store, cache=NullCache())

    assert all(element_id not in result.drafts for element_id in omitted)
    assert all(
        entry.element_id not in omitted for entry in result.rendered.provenance
    )


def test_optional_clauses_appear_only_because_the_case_asked_for_them(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)
    requested = set(case.facts.include_optional)

    result = generate(case.template, case.facts, config=config, store=store, cache=NullCache())
    rendered_ids = {entry.element_id for entry in result.rendered.provenance}
    optional_ids = {element_id for element_id, _ in case.template.optional_blocks()}

    assert requested <= rendered_ids
    assert not (optional_ids - requested) & rendered_ids


def test_the_run_is_auditable_afterwards(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)

    result = generate(case.template, case.facts, config=config, store=store, cache=NullCache())
    calls = store.runs.calls(result.run_id)
    document = store.documents.get(result.document_id)

    assert calls, "every model call is traced"
    assert all(row["prompt_hash"] and row["model"] for row in calls)
    assert document["template_id"] == case.template.template_id
    assert store.documents.rendered(result.document_id).text == result.rendered.text
    assert store.documents.facts(result.document_id).values == case.facts.values


def test_missing_intake_values_are_reported_as_blockers_not_invented(learned, config, store, doc_type):
    case = learned[doc_type]
    store.templates.save(case.template)
    thin = CaseFacts(doc_type=doc_type, values={}, narrative=case.facts.narrative)

    result = generate(case.template, thin, config=config, store=store, cache=NullCache())

    assert result.escalated
    assert any(item.check == "required_slots" for item in result.validation.blockers())


def test_learning_from_a_single_document_is_refused(learned, config, store, doc_type):
    with pytest.raises(PipelineError):
        learn(learned[doc_type].docs[:1], config=config, store=store, cache=NullCache())
