"""Aligning the same section across documents.

Exact key match first. Then merge clusters that the annotator gave the same
semantic role and that never appear in the same document: that is what turns
"Witness List" and "Expert Witnesses" into one section with two titles, which
string similarity alone would never do.
"""

from __future__ import annotations

from lps.parsing import has_ordinal, snake, strip_ordinal
from lps.schemas import DocAnnotation, ParsedDoc
from lps.induction.types import SectionCluster


def align_sections(docs: list[ParsedDoc], annotations: dict[str, DocAnnotation]) -> list[SectionCluster]:
    clusters: dict[str, SectionCluster] = {}

    for doc in docs:
        section_count = max(len(doc.sections), 1)
        for section in doc.sections:
            cluster = clusters.get(section.key)
            if cluster is None:
                cluster = SectionCluster(
                    section_id=section.key,
                    canonical_title=strip_ordinal(section.title),
                    level=section.level,
                    numbering="roman" if has_ordinal(section.title) else "none",
                )
                clusters[section.key] = cluster
            cluster.titles[section.title] += 1
            cluster.doc_ids.add(doc.doc_id)
            cluster.position += section.order_index / section_count
            annotation = annotations.get(doc.doc_id)
            role = annotation.role_of(section.key) if annotation else None
            if role and role != "other":
                cluster.role = role

    for cluster in clusters.values():
        cluster.position /= max(len(cluster.doc_ids), 1)

    return merge_role_variants(sorted(clusters.values(), key=lambda c: c.position))


def merge_role_variants(clusters: list[SectionCluster]) -> list[SectionCluster]:
    """Fold differently-titled sections that play the same role into one cluster.

    The "never in the same document" condition is what keeps this safe: two
    sections that co-occur are two sections, however similar their role label.
    """
    merged: list[SectionCluster] = []
    for cluster in clusters:
        target = next(
            (
                candidate
                for candidate in merged
                if candidate.role == cluster.role
                and cluster.role != "other"
                and not candidate.doc_ids & cluster.doc_ids
            ),
            None,
        )
        if target is None:
            merged.append(cluster)
            continue
        target.titles.update(cluster.titles)
        target.doc_ids |= cluster.doc_ids
        target.canonical_title = strip_ordinal(target.titles.most_common(1)[0][0])
        target.section_id = snake(target.canonical_title)
    return merged
