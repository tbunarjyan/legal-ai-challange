"""Merging the several ways one firm phrases the same line.

The first grouping pass is deliberately strict, so it keeps
"Award severance compensation of {x}" and "If reinstatement is not feasible, award
severance compensation of {x}" apart. Left that way, both end up in the template
and the generated document asks for severance twice.

This pass merges them, under three conditions that make a looser similarity
threshold safe:

  * the lines carry slots, and the same ones, so they are about the same values.
    Text with no slots is left alone: two short lines can look similar and mean
    entirely different things, as two attorneys' names in a signature block do.
  * disjoint documents, because a firm that writes both lines in one filing means
    both.
  * still alike, measured in the space `induction/similarity.py` fits to the batch
    rather than by counting matching characters, and alike to every phrasing already
    merged rather than only to the one being rendered.

The measure is the reason this pass can be loose at all. Character overlap cannot
separate these clauses from each other: `Declare the dismissal of {date_1} null and
void` scores 0.44 against `Award back pay from {date_1}`, which is higher than the
0.30 that `Severance payment of {money_1} if reinstatement is refused` scores
against the same clause phrased as a condition. Weighted tokens put the first pair
at 0.03 and the second at 0.29, so there is somewhere to put a threshold.

The merged element keeps every observed phrasing as a variant, renders the most
frequent one, and is flagged for review when the corpus is split.
"""

from __future__ import annotations

import statistics

from lps.induction.similarity import LineSimilarity
from lps.induction.thresholds import VARIANT_SIMILARITY
from lps.induction.types import LineGroup, SectionCluster


def merge_variants(
    cluster: SectionCluster, space: LineSimilarity, *, threshold: float = VARIANT_SIMILARITY
) -> None:
    """Fold each of the cluster's slot lines into an earlier one it restates.

    `threshold` is a parameter rather than only a setting because the evaluation
    harness calibrates it: `lps calibrate` sweeps it against held-out recall.
    """
    merged: list[LineGroup] = []

    for group in cluster.groups:
        target = _match(group, merged, space, threshold) if group.placeholders else None
        if target is None:
            merged.append(group)
            continue
        _absorb(target, group)

    merged.sort(key=lambda item: item.position)
    cluster.groups = merged
    for index, group in enumerate(cluster.groups):
        group.index = index


def _match(
    group: LineGroup, merged: list[LineGroup], space: LineSimilarity, threshold: float
) -> LineGroup | None:
    best: LineGroup | None = None
    best_score = threshold

    for candidate in merged:
        if candidate.placeholders != group.placeholders:
            continue
        if set(candidate.raw_by_doc) & set(group.raw_by_doc):
            continue
        score = _linkage(group, candidate, space)
        if score >= best_score:
            best, best_score = candidate, score

    return best


def _linkage(group: LineGroup, candidate: LineGroup, space: LineSimilarity) -> float:
    """How alike this line is to the least alike phrasing already in the group.

    Comparing against the representative alone lets a group grow by chaining: in the
    contract corpus, "Additional crew and operational costs: {money_1}" accepted
    "Additional equipment rental costs" on the strength of one shared word, and then
    accepted "Legal fees and court costs" on the strength of another. The three are
    separate line items of a damages schedule and collapsing them loses two amounts.

    Requiring every member to be alike is the standard conservative choice, and it
    costs nothing where a merge is genuine: three ways of writing "A. <kind>
    Agreement dated {date_1}" resemble each other as much as they resemble the first
    one recorded.
    """
    return min(
        space.cosine(group.masked, phrasing)
        for phrasing in [candidate.masked, *candidate.alternates]
    )


def _absorb(target: LineGroup, group: LineGroup) -> None:
    """Fold one group into another, keeping the better-supported phrasing.

    The phrasing that loses is kept as an alternate rather than dropped: it is a way
    this firm writes the clause, so a filing that used it should still be recognised
    as containing the clause.
    """
    positions = [target.position] * target.support + [group.position] * group.support
    losing = target.masked if group.support > target.support else group.masked
    if group.support > target.support:
        target.masked = group.masked

    target.alternates.extend(group.alternates)
    if losing != target.masked and losing not in target.alternates:
        target.alternates.append(losing)

    target.raw_by_doc.update(group.raw_by_doc)
    target.values_by_doc.update(group.values_by_doc)
    target.sources.extend(group.sources)
    target.position = statistics.fmean(positions)
