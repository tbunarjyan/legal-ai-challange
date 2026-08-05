"""The ranking that settles disagreements, and the record it leaves behind."""

from __future__ import annotations

import pytest

from lps.conflicts import (
    CORPUS,
    CRITIC,
    DRAFTER,
    LAWYER,
    ORDER,
    SYNTHESIZER,
    VALIDATORS,
    AuthorityError,
    rank,
    resolve,
)
from lps.parsing import load_doc_type
from lps.pipeline import learn
from lps.storage import NullCache


def test_the_ranking_puts_a_human_above_evidence_and_evidence_above_every_model():
    assert rank(LAWYER) < rank(CORPUS) < rank(VALIDATORS) < rank(CRITIC) < rank(DRAFTER)
    assert rank(SYNTHESIZER) == len(ORDER) - 1


def test_a_resolution_carries_the_authority_of_whoever_won():
    event = resolve(
        stage="TEMPLATE_QA",
        winner=CORPUS,
        loser=SYNTHESIZER,
        subject="relief_sought.00",
        reason="Wording appears in no source document.",
    )

    assert event.winner == CORPUS
    assert event.rank == rank(CORPUS)


def test_a_model_cannot_be_recorded_as_overruling_a_deterministic_check():
    """The hierarchy is enforced where it is reported, not only where it is documented."""
    with pytest.raises(AuthorityError, match="cannot overrule"):
        resolve(
            stage="AWAITING_REVIEW",
            winner=DRAFTER,
            loser=VALIDATORS,
            subject="locked_spans",
            reason="The drafter preferred its own wording.",
        )


def test_a_party_cannot_overrule_itself():
    with pytest.raises(AuthorityError):
        resolve(stage="REDRAFT", winner=CRITIC, loser=CRITIC, subject="x", reason="")


def test_an_unranked_party_is_refused_rather_than_assumed_harmless():
    with pytest.raises(AuthorityError, match="not a party"):
        resolve(stage="DRAFT", winner="marketing", loser=DRAFTER, subject="x", reason="")


def test_a_resolution_outlives_the_job_that_produced_it(config, store):
    """The question "why is this not the wording the model proposed" outlives the response."""
    docs = load_doc_type(config.corpus_dir, "dps")
    result = learn(docs, config=config, store=store, cache=NullCache())

    stored = store.runs.conflicts(result.run_id)

    assert stored, "learning this corpus overrules the synthesizer at least once"
    assert [event.model_dump() for event in stored] == [
        event.model_dump() for event in sorted(result.conflicts, key=lambda event: event.rank)
    ]
    assert all(event.winner == CORPUS and event.loser == SYNTHESIZER for event in stored)
