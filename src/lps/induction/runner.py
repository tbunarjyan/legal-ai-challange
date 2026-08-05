"""The induction entry point: parsed documents in, Induction out."""

from __future__ import annotations

import re
from collections import Counter

from lps.schemas import DocAnnotation, ListShape, ParsedDoc
from lps.induction.alignment import align_sections
from lps.induction.coreference import merge_coreferent
from lps.induction.grouping import group_lines
from lps.induction.masking import build_mask_map, collect_statutes
from lps.induction.similarity import fit
from lps.induction.thresholds import VARIANT_SIMILARITY
from lps.induction.types import Induction, SectionCluster
from lps.induction.variables import collect_variables
from lps.induction.variants import merge_variants
from lps.settings import section, setting

# Structural list shapes: lettered exhibits, numbered bold items. Learned per
# section, because the same shape appears in several sections at different lengths.
LIST_PATTERNS: dict[str, str] = dict(section("induction.list_shapes"))
MIN_LIST_LENGTH: int = int(setting("induction.min_list_length"))


def induce(
    docs: list[ParsedDoc],
    annotations: dict[str, DocAnnotation],
    *,
    variant_threshold: float = VARIANT_SIMILARITY,
) -> Induction:
    """Parsed documents in, Induction out.

    `variant_threshold` is exposed so the evaluation harness can sweep it; the
    default is the calibrated value in the configuration file.
    """
    mask_maps = {doc.doc_id: build_mask_map(doc) for doc in docs}
    clusters = align_sections(docs, annotations)

    for cluster in clusters:
        group_lines(cluster, docs, mask_maps)

    # Fitted after grouping and before merging, on every line the batch contains, so
    # a word's weight reflects this corpus rather than a general-purpose word list.
    space = fit(group.masked for cluster in clusters for group in cluster.groups)
    for cluster in clusters:
        merge_variants(cluster, space, threshold=variant_threshold)

    labels: dict[str, str] = {}
    for doc in docs:
        labels.update(doc.labels)

    induction = Induction(
        doc_type=docs[0].doc_type,
        doc_ids=[doc.doc_id for doc in docs],
        clusters=clusters,
        variables=collect_variables(clusters, docs),
        known_statutes=collect_statutes(docs),
        protected_lines=protected_lines(annotations),
        document_title=Counter(doc.title for doc in docs).most_common(1)[0][0],
        header_fields=list(docs[0].metadata),
        labels=labels,
        list_shapes=list_shapes(clusters),
    )

    # Last, because it reads the grouped lines to learn which words are specific
    # enough to prove that two detected values are the same one.
    merge_coreferent(induction)
    return induction


def protected_lines(annotations: dict[str, DocAnnotation]) -> set[str]:
    """Every line an annotator copied out as not-to-be-reworded, across the corpus.

    Kept as text rather than per document: the same clause appears in several
    filings, and one annotator noticing it is enough to raise the question.
    """
    return {
        line.strip()
        for annotation in annotations.values()
        for section in annotation.sections
        for line in section.protected_candidates
        if line.strip()
    }


def list_shapes(clusters: list[SectionCluster]) -> list[ListShape]:
    """Lists every document writes at the same length, per section.

    Unanimity is the bar: if the documents that have the section disagree about
    how many items it holds, there is no length to enforce and none is claimed.
    """
    shapes: list[ListShape] = []
    for kind, pattern in LIST_PATTERNS.items():
        regex = re.compile(pattern)
        for cluster in clusters:
            counts = {
                sum(1 for group in cluster.groups if regex.match(group.raw_by_doc.get(doc_id, "")))
                for doc_id in cluster.doc_ids
            }
            if len(counts) != 1:
                continue
            count = counts.pop()
            if count >= MIN_LIST_LENGTH:
                shapes.append(
                    ListShape(
                        id=f"{cluster.section_id}_{kind}",
                        section_id=cluster.section_id,
                        pattern=pattern,
                        count=count,
                    )
                )
    return shapes
