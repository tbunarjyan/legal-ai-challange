"""Collapsing a cluster's lines into shared patterns.

Groups are keyed by (occurrence, masked text). The occurrence counter keeps a
line that repeats inside one document as separate elements: a damages section
with three "Subtotal" lines has three of them, not one.
"""

from __future__ import annotations

import statistics
from difflib import SequenceMatcher

from lps.parsing import snake, strip_ordinal
from lps.schemas import ParsedDoc, SourceRef
from lps.induction.masking import mask_line
from lps.induction.thresholds import NEAR_MATCH_RATIO
from lps.induction.types import PLACEHOLDER, LineGroup, SectionCluster

GroupKey = tuple[int, str]


def group_lines(
    cluster: SectionCluster, docs: list[ParsedDoc], mask_maps: dict[str, list[tuple[str, str]]]
) -> None:
    by_key: dict[GroupKey, LineGroup] = {}
    positions: dict[GroupKey, list[float]] = {}
    occurrences: dict[tuple[str, str], int] = {}

    for doc in docs:
        for section in _sections_of(cluster, doc):
            line_count = max(len(section.lines), 1)
            for index, line in enumerate(section.lines):
                masked, values = mask_line(line.text, mask_maps[doc.doc_id])
                occurrence = occurrences.get((doc.doc_id, masked), 0)
                occurrences[(doc.doc_id, masked)] = occurrence + 1

                key = match_existing(masked, occurrence, by_key)
                group = by_key.get(key)
                if group is None:
                    group = LineGroup(masked=masked, position=0.0)
                    by_key[key] = group
                    positions[key] = []
                else:
                    _record_alternate(group, masked)
                if doc.doc_id not in group.raw_by_doc:
                    group.raw_by_doc[doc.doc_id] = line.text
                    group.values_by_doc[doc.doc_id] = values
                    group.sources.append(
                        SourceRef(
                            doc_id=doc.doc_id,
                            start_line=line.number,
                            end_line=line.number,
                            text=line.text,
                        )
                    )
                positions[key].append(index / line_count)

    for key, group in by_key.items():
        group.position = statistics.fmean(positions[key])

    cluster.groups = sorted(by_key.values(), key=lambda g: g.position)
    for index, group in enumerate(cluster.groups):
        group.index = index


def _record_alternate(group: LineGroup, masked: str) -> None:
    """Remember a phrasing that near-matched into this group.

    Only when it carries exactly the same placeholders. A near-match with a
    different set of values is the same sentence saying something else, and turning
    it into a pattern would capture values into variables the template never named.
    """
    if masked == group.masked or masked in group.alternates:
        return
    if sorted(set(PLACEHOLDER.findall(masked))) != group.placeholders:
        return
    group.alternates.append(masked)


def _sections_of(cluster: SectionCluster, doc: ParsedDoc):
    """Every section of this document that belongs to the cluster.

    A merged cluster answers to any of its observed titles, which is how the two
    differently-named witness sections contribute to one set of groups.
    """
    keys = {snake(title) for title in cluster.titles} | {cluster.section_id}
    return [
        section
        for section in doc.sections
        if section.key in keys or snake(strip_ordinal(section.title)) in keys
    ]


def match_existing(masked: str, occurrence: int, groups: dict[GroupKey, LineGroup]) -> GroupKey:
    """Exact masked match, else the closest group above the similarity threshold.

    Only groups at the same occurrence index are candidates, so the second
    "Subtotal" line never merges into the first.
    """
    exact = (occurrence, masked)
    if exact in groups:
        return exact

    best_key, best_ratio = exact, 0.0
    for key in groups:
        if key[0] != occurrence:
            continue
        ratio = SequenceMatcher(None, masked, key[1]).ratio()
        if ratio > best_ratio:
            best_key, best_ratio = key, ratio
    return best_key if best_ratio >= NEAR_MATCH_RATIO else exact
