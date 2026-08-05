"""Deciding which detected values are one value, and refusing to guess.

The merges the corpus proves, the merges it only appears to prove, and the guard
that stops a wrong one reaching a document.
"""

from __future__ import annotations

import json

from lps.agents import AgentContext, synthesize
from lps.induction import (
    Induction,
    VariableCandidate,
    anchor_vocabulary,
    anchors_between,
    induce,
    merge_coreferent,
)
from lps.parsing import parse_markdown
from lps.schemas import DocAnnotation, Example, SynthesisResult
from lps.templating import build_template, run_template_qa
from lps.templating.builder import build_name_map
from lps.templating.payload import synthesis_payload
from tests.test_provider import ScriptedProvider

DOC = """# DISMISSAL PROTECTION SUIT

**Case No.:** DPS-2024-001
**Court:** Labor Court Munich

## PLAINTIFF
**Name:** Maria Schmidt

## STATEMENT OF CLAIM

### I. FACTUAL BACKGROUND
{lines}
"""

# The words these tests treat as specific enough to mean something. Supplied
# explicitly so a rule can be tested without also testing which words a corpus
# happens to make informative.
VOCABULARY = frozenset({"dismissal", "notice", "damages", "served", "dated"})


def induction_of(docs) -> Induction:
    return induce(docs, {doc.doc_id: DocAnnotation(doc_id=doc.doc_id) for doc in docs})


def candidate(name: str, values: dict[str, str], context: str, hint: str = "date"):
    return VariableCandidate(
        induced_name=name,
        type_hint=hint,
        context=context,
        examples=[Example(doc_id=doc_id, value=value) for doc_id, value in values.items()],
    )


# Deliberately unalike, so each becomes its own line pattern. Ten near-identical
# lines collapse into one group and would leave "dismissal" in half the corpus.
FILLER = [
    "- The works council was consulted before the decision.",
    "- Payroll records were produced on request.",
    "- A performance review had been completed that spring.",
    "- The plaintiff's department was reorganised.",
    "- Two colleagues transferred to another site.",
    "- No written warning preceded the decision.",
]


def _doc_with(*sentences: str):
    """A filing whose factual background contains these sentences, among others.

    The filler matters: a word carried by every line of a corpus is not specific
    enough to prove anything, so a two-line corpus can prove nothing at all.
    """
    lines = [sentence.replace("<<HERE>>", "March 1, 2024") for sentence in sentences] + FILLER
    return parse_markdown(DOC.format(lines="\n".join(lines)), doc_id="d1", doc_type="dps")


# --- what the corpus proves -------------------------------------------------


def test_one_date_stated_in_three_sentences_becomes_one_variable(dps):
    """The dismissal date is written three ways across the corpus, and asked for once."""
    induction = induction_of(dps.docs)

    dates = [name for name, spec in induction.variables.items() if spec.type_hint == "date"]
    assert len(dates) == 6, "eleven detected dates, six distinct values"

    termination = induction.variables["factual_background_01__date_1"]
    assert sorted(termination.merged_from) == [
        "factual_background_11__date_2",
        "relief_sought_04__date_1",
    ]
    assert len(termination.contexts) == 3, "every sentence the value appears in is kept"
    assert induction.aliases["relief_sought_04__date_1"] == "factual_background_01__date_1"


def test_a_merge_keeps_every_value_and_says_what_licensed_it():
    left = candidate(
        "a__date_1",
        {"d1": "March 1, 2024", "d2": "April 1, 2024"},
        "- Dismissal notice dated <<HERE>>.",
    )
    right = candidate(
        "b__date_1",
        {"d1": "March 1, 2024", "d2": "April 1, 2024", "d3": "May 1, 2024"},
        "- The dismissal notice of <<HERE>> was served.",
    )
    induction = Induction(
        doc_type="dps",
        doc_ids=["d1", "d2", "d3"],
        # The two sentences plus enough other lines that "dismissal" is not simply
        # what every line in this corpus says.
        clusters=induction_of([_doc_with(left.context, right.context)]).clusters,
        variables={"a__date_1": left, "b__date_1": right},
        known_statutes=[],
    )

    merges = merge_coreferent(induction)

    assert len(merges) == 1
    merge = merges[0]
    assert merge.canonical == "b__date_1", "the widest evidence keeps the name"
    assert merge.folded == ("a__date_1",)
    assert merge.anchors == ("dismissal", "notice")
    assert merge.agreeing_docs == 3

    merged = induction.variables["b__date_1"]
    assert len(merged.examples) == 3, "no observed value is lost"
    assert len(merged.contexts) == 2
    assert "a__date_1" not in induction.variables


def test_the_synthesiser_is_shown_every_sentence_a_merged_value_appears_in(dps):
    payload = synthesis_payload(induction_of(dps.docs))

    merged = next(
        variable
        for variable in payload["variables"]
        if variable["induced_name"] == "factual_background_01__date_1"
    )
    assert len(merged["also_appears_in"]) == 2

    single = next(
        variable for variable in payload["variables"] if variable["induced_name"] == "date_filed"
    )
    assert "also_appears_in" not in single, "only asked about values stated more than once"


# --- what the corpus only appears to prove ----------------------------------


def test_every_merge_the_corpus_licensed_is_licensed_for_both_reasons(dps, cfd):
    """Value agreement alone never merges anything: a shared informative word is also required.

    Stated over whatever the corpora contain rather than over named candidates,
    because which candidates survive depends on how the variant pass grouped the
    lines, and this rule does not.
    """
    for docs in (dps.docs, cfd.docs):
        induction = induction_of(docs)
        vocabulary = anchor_vocabulary(induction.clusters)

        for member, canonical in induction.aliases.items():
            merged = induction.variables[canonical]
            words = {word for context in merged.contexts for word in context.lower().split()}
            assert words & vocabulary, f"{member} merged into {canonical} on no informative word"

        assert induction.aliases, "both corpora do state some value in more than one sentence"


def test_one_agreeing_document_is_not_enough_to_prove_identity():
    left = candidate("a__date_1", {"d1": "March 1, 2024"}, "- Dismissal notice dated <<HERE>>.")
    right = candidate(
        "b__date_1", {"d1": "March 1, 2024"}, "- The dismissal notice of <<HERE>> was served."
    )
    assert anchors_between(left, right, VOCABULARY) is None


def test_a_value_that_disagrees_in_any_document_blocks_the_merge():
    left = candidate(
        "a__date_1",
        {"d1": "March 1, 2024", "d2": "April 1, 2024", "d3": "May 1, 2024"},
        "- Dismissal notice dated <<HERE>>.",
    )
    right = candidate(
        "b__date_1",
        {"d1": "March 1, 2024", "d2": "April 1, 2024", "d3": "June 9, 2024"},
        "- The dismissal notice of <<HERE>> was served.",
    )
    assert anchors_between(left, right, VOCABULARY) is None, "two agree, one does not"


def test_values_of_different_types_are_never_merged():
    shared = "- Damages of <<HERE>>."
    left = candidate("a__date_1", {"d1": "5", "d2": "5"}, shared, hint="date")
    right = candidate("b__money_1", {"d1": "5", "d2": "5"}, shared, hint="money")
    assert anchors_between(left, right, VOCABULARY) is None


def test_sentences_with_no_word_in_common_are_not_merged():
    left = candidate(
        "a__date_1", {"d1": "March 1, 2024", "d2": "April 1, 2024"}, "- Completion deadline: <<HERE>>."
    )
    right = candidate(
        "b__date_1",
        {"d1": "March 1, 2024", "d2": "April 1, 2024"},
        "- Award pre-judgment interest from <<HERE>>.",
    )
    assert anchors_between(left, right, VOCABULARY) is None


def test_a_word_most_lines_carry_cannot_license_a_merge():
    """Frequency, not a hard-coded list, is what stops "plaintiff" proving anything."""
    text = DOC.format(lines="\n".join(f"- The Plaintiff states item {index}." for index in range(10)))
    doc = parse_markdown(text, doc_id="d1", doc_type="dps")
    vocabulary = anchor_vocabulary(induction_of([doc]).clusters)

    assert "plaintiff" not in vocabulary, "in this corpus every line says it"

    values = {"d1": "March 1, 2024", "d2": "April 1, 2024"}
    left = candidate("a__date_1", values, "- The Plaintiff was dismissed <<HERE>>.")
    right = candidate("b__date_1", values, "- The Plaintiff seeks relief from <<HERE>>.")
    assert anchors_between(left, right, vocabulary) is None


# --- the guard --------------------------------------------------------------


# The hire date and the dismissal date differ in all five filings, so naming them
# one field is a mistake the documents can catch.
CONFUSED = SynthesisResult(
    variable_names={
        "factual_background_01__date_1": "termination_date",
        "plaintiff_hire_date": "termination_date",
    }
)


def test_a_merge_the_documents_contradict_is_refused(dps):
    """The synthesiser may name two different values the same thing; the builder will not.

    Applying it would render one intake value into two sentences the corpus fills
    differently, so the contradicted value keeps a field of its own.
    """
    template = build_template(induction_of(dps.docs), CONFUSED, template_id="dps-test")

    assert "termination_date" in template.variables
    assert "termination_date_2" in template.variables, "the contradicted value kept its own field"
    assert template.variables["termination_date_2"].split_from == "termination_date"
    assert template.variables["termination_date"].split_from is None

    kept = {example.doc_id: example.value for example in template.variables["termination_date"].examples}
    split = {
        example.doc_id: example.value for example in template.variables["termination_date_2"].examples
    }
    assert kept != split, "both values survived, which is the point of refusing"


def test_a_refused_merge_is_reported_with_the_documents_that_forced_it(dps):
    template = build_template(induction_of(dps.docs), CONFUSED, template_id="dps-test")
    report = run_template_qa(template, dps.docs)

    warning = next(issue for issue in report.warnings() if issue.element_id == "termination_date_2")
    assert "'termination_date'" in warning.message
    assert "vs" in warning.message, "the reviewer is shown the two values that differ"


def test_a_name_the_documents_agree_on_is_still_merged(dps):
    """The guard refuses contradictions only; a sound merge is left alone."""
    synthesis = SynthesisResult(
        variable_names={
            "factual_background_01__date_1": "termination_date",
            "documents_attached_02__date_1": "notice_date",
        }
    )
    template = build_template(induction_of(dps.docs), synthesis, template_id="dps-test")

    assert not any(spec.split_from for spec in template.variables.values())


def test_a_synthesis_that_names_nothing_goes_back_for_repair(dps, config):
    """Naming is why the synthesiser is called, so a reply without it is not an answer.

    Roughly one call in four the cheapest OpenAI tier returns a well-formed
    `SynthesisResult` with `variable_names` empty. Nothing downstream fails, and the
    intake form ends up asking a lawyer to fill `factual_background_01__date_1`.
    """
    named = json.dumps(
        {
            "variable_names": {
                name: f"named_{index}"
                for index, name in enumerate(sorted(induction_of(dps.docs).variables))
            }
        }
    )
    provider = ScriptedProvider('{"variable_names": {}}', named)
    ctx = AgentContext(config=config, provider=provider)

    result = synthesize(ctx, induction_of(dps.docs))

    assert len(provider.prompts) == 2, "the empty reply was sent back"
    assert "variable_names` is missing" in provider.prompts[1]
    assert result.variable_names, "the second reply was accepted"


def test_a_folded_placeholder_still_resolves_to_the_merged_name(dps):
    """The relief line keeps its own placeholder, which must find the merged variable."""
    induction = induction_of(dps.docs)
    synthesis = SynthesisResult(
        variable_names={"factual_background_01__date_1": "termination_date"}
    )

    name_map = build_name_map(induction, synthesis)
    folded = [
        member
        for member, canonical in induction.aliases.items()
        if canonical == "factual_background_01__date_1"
    ]
    assert folded, "the dismissal date is stated in more than one sentence"
    assert all(name_map[member] == "termination_date" for member in folded)

    template = build_template(induction, synthesis, template_id="dps-test")
    relief = next(section for section in template.sections if section.section_id == "relief_sought")
    patterns = [block.pattern for block in relief.content if getattr(block, "pattern", None)]
    assert any("{termination_date}" in pattern for pattern in patterns)
