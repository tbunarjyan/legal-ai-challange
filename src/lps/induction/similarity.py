"""How alike two lines are, measured in a space fitted to this corpus.

The first version of this compared masked lines with `difflib.SequenceMatcher`,
which counts matching characters. That is the wrong unit for the question being
asked. "Award severance compensation of {money_1}" and "If reinstatement is not
feasible, award severance compensation of {money_1}" are one clause the firm
phrases two ways, and character overlap reads them as 70% alike because one is
half as long again as the other. Meanwhile two attorneys' names in a signature
block are 85% alike as strings and have nothing to do with each other.

So lines are compared as weighted token sets instead, and the weights are fitted
to the batch being learned from:

  * A token is a word or a pair of adjacent words. Pairs are what keep a little
    word order in a bag-of-words measure.
  * Each token's weight is its inverse document frequency over the corpus's own
    lines. A word in almost every line carries almost no weight, so "plaintiff"
    stops driving similarity and "reinstatement" starts.

The dismissal corpus's relief sections hold eleven slot-bearing clauses, which by
hand are four requests worded three ways each: reinstatement, a declaration that the
dismissal was void, continued salary, severance. That labelling makes 10 of the 55
pairs right to merge and 45 wrong, and the two measures order them differently.

By character ratio the right pairs run 0.30 to 0.87 and the wrong ones 0.22 to 0.52,
and they overlap the wrong way round. The weakest right pair, at 0.295, is the
severance request written twice: `Severance payment of {money_1} (3 years' salary) if
reinstatement impossible` and `If reinstatement is not feasible, award severance
compensation of {money_1} (6 months' salary)`. The strongest wrong pair, at 0.522, is
that first line against `Award back pay from {date_1}, until actual reinstatement` -
a different request that shares a word and a shape.

By weighted cosine the right pairs run 0.222 to 0.736 and the wrong ones 0 to 0.217:
every wrong merge below every right one, and that pair inverted to 0.290 against
0.031. The margin at the boundary is a thousandth of a point, which is five documents
talking rather than a boundary to trust, so the calibrated threshold sits at 0.35,
well above it: no wrong merge on this corpus, at the price of missing the weakest
right ones. What the measure buys is the ordering, not the size of the gap.

Nothing here is trained and nothing is neural: the only thing learned is the
weighting, from the documents in front of it. `LineSimilarity` is a protocol so an
embedding model can be dropped in behind the same method, which is what it would
take to also see that "dismissed" and "terminated" are the same word.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterable, Protocol

# Words, and placeholders kept whole so `{date_1}` is one token rather than a
# stray "date" that would match the word "date" in prose.
TOKEN = re.compile(r"\{[^}]+\}|[a-z0-9§]+")


class LineSimilarity(Protocol):
    """What the induction passes need of a similarity measure."""

    def cosine(self, left: str, right: str) -> float: ...


def tokens(text: str) -> list[str]:
    """Words and placeholders, plus adjacent pairs to retain some word order."""
    words = TOKEN.findall(text.lower())
    pairs = [f"{first}|{second}" for first, second in zip(words, words[1:])]
    return words + pairs


@dataclass(frozen=True)
class LineSpace:
    """Token weights fitted to one batch of documents."""

    weights: dict[str, float] = field(default_factory=dict)
    # Weight given to a token the corpus never showed. Fitting happens on the
    # batch being learned from, and matching later reads unseen filings, whose
    # words are the rarest evidence there is rather than the least important.
    unseen: float = 1.0

    def weight(self, token: str) -> float:
        return self.weights.get(token, self.unseen)

    def vector(self, text: str) -> dict[str, float]:
        """One line as a weighted token set, L2-normalised."""
        counts: dict[str, int] = {}
        for token in tokens(text):
            counts[token] = counts.get(token, 0) + 1

        raw = {token: count * self.weight(token) for token, count in counts.items()}
        norm = math.sqrt(sum(value * value for value in raw.values()))
        return {token: value / norm for token, value in raw.items()} if norm else {}

    def cosine(self, left: str, right: str) -> float:
        """Are these the same line? Symmetric, and penalises what either one lacks."""
        ours, theirs = self.vector(left), self.vector(right)
        shared = set(ours) & set(theirs)
        return sum(ours[token] * theirs[token] for token in shared)


def fit(lines: Iterable[str]) -> LineSpace:
    """Weight every token by how few of the corpus's lines carry it.

    Smoothed so a token in every line still has a weight, and shifted by one so the
    weights of a one-line corpus do not all collapse to zero.
    """
    documents = [set(tokens(line)) for line in lines]
    total = len(documents)
    if not total:
        return LineSpace()

    frequency: dict[str, int] = {}
    for document in documents:
        for token in document:
            frequency[token] = frequency.get(token, 0) + 1

    weights = {
        token: math.log((1 + total) / (1 + count)) + 1.0 for token, count in frequency.items()
    }
    # An unseen token is rarer than anything observed, so it is weighted as though
    # it appeared in no line at all.
    return LineSpace(weights=weights, unseen=math.log(1 + total) + 1.0)
