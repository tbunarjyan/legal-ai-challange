"""Who wins when two parts of the system disagree, in one place.

The system has no agent-to-agent negotiation, so a disagreement is never settled
by argument. It is settled by rank, and the rank is fixed here rather than decided
at each site where a disagreement happens:

    lawyer      a named human. Overrules everything, including the corpus.
    corpus      what the filings actually say. Beats any claim about them.
    validators  deterministic checks on the finished text. Not arguable.
    pipeline    mechanical fact, such as a call that failed. Not arguable either.
    critic      a model reviewing another model's prose.
    drafter     a model writing prose.
    synthesizer a model naming variables and writing instructions.

`resolve` refuses to record a resolution that inverts this order, so the hierarchy
is enforced by the code that reports it rather than asserted in a document. A
caller that lets a drafter overrule a validator raises here instead of shipping a
document with a plausible-looking audit trail.
"""

from __future__ import annotations

from lps.schemas import ConflictEvent

LAWYER = "lawyer"
CORPUS = "corpus"
VALIDATORS = "validators"
PIPELINE = "pipeline"
CRITIC = "critic"
DRAFTER = "drafter"
SYNTHESIZER = "synthesizer"

# Highest authority first. Index is the rank carried on every recorded event.
ORDER: tuple[str, ...] = (LAWYER, CORPUS, VALIDATORS, PIPELINE, CRITIC, DRAFTER, SYNTHESIZER)


class AuthorityError(RuntimeError):
    """A resolution was recorded that the ranking does not permit."""


def rank(party: str) -> int:
    try:
        return ORDER.index(party)
    except ValueError:
        raise AuthorityError(f"'{party}' is not a party in the ranking: {', '.join(ORDER)}.") from None


def resolve(*, stage: str, winner: str, loser: str, subject: str, reason: str) -> ConflictEvent:
    """Record one resolution, refusing any that the ranking forbids."""
    winner_rank, loser_rank = rank(winner), rank(loser)
    if winner_rank >= loser_rank:
        raise AuthorityError(
            f"'{winner}' cannot overrule '{loser}' at {stage}: "
            f"the ranking puts {' > '.join(ORDER)}."
        )
    return ConflictEvent(
        stage=stage,
        winner=winner,
        loser=loser,
        subject=subject,
        reason=reason,
        rank=winner_rank,
    )
