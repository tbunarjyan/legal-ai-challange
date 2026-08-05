"""Pattern detection across N documents. No model calls.

Everything that can be decided from evidence happens here:

  masking    - replace typed values so sentences that differ only in case-specific
               values collapse onto one pattern.
  alignment  - group the same section across documents, so a template is learned
               from the whole batch rather than from one document.
  grouping   - split each section's lines into shared boilerplate, slot-bearing
               sentences and case-specific prose, with support and sources.
  similarity - a token space fitted to the batch, so "how alike are these lines"
               is answered by weighted words rather than matching characters.
  variables  - one named candidate per detected value, with its context.
  coreference- fold the candidates the documents prove are one value, so a date
               stated in three sentences becomes one intake field rather than three.

What it deliberately does not do is name variables or write drafting
instructions. Naming a masked date "hire_date" is a language judgement, so it is
left to the synthesiser agent.
"""

from __future__ import annotations

from lps.induction.alignment import align_sections, merge_role_variants
from lps.induction.coreference import (
    Coreference,
    anchor_vocabulary,
    anchors_between,
    merge_coreferent,
    normalise,
)
from lps.induction.grouping import group_lines
from lps.induction.masking import ACT_ACRONYM, STATUTE, build_mask_map, collect_statutes, mask_line
from lps.induction.runner import induce
from lps.induction.similarity import LineSimilarity, LineSpace, fit, tokens
from lps.induction.thresholds import (
    MAJORITY_SUPPORT,
    MAX_EXEMPLARS,
    MIN_SHARED_SUPPORT,
    NEAR_MATCH_RATIO,
    VARIANT_SIMILARITY,
)
from lps.induction.types import Induction, LineGroup, SectionCluster, VariableCandidate
from lps.induction.variables import TARGET_MARKER, collect_variables, induced_name, type_hint
from lps.induction.variants import merge_variants

__all__ = [
    "ACT_ACRONYM",
    "MAJORITY_SUPPORT",
    "MAX_EXEMPLARS",
    "MIN_SHARED_SUPPORT",
    "NEAR_MATCH_RATIO",
    "VARIANT_SIMILARITY",
    "STATUTE",
    "TARGET_MARKER",
    "Coreference",
    "Induction",
    "LineGroup",
    "LineSimilarity",
    "LineSpace",
    "SectionCluster",
    "VariableCandidate",
    "align_sections",
    "anchor_vocabulary",
    "anchors_between",
    "build_mask_map",
    "collect_statutes",
    "collect_variables",
    "fit",
    "group_lines",
    "induce",
    "induced_name",
    "mask_line",
    "tokens",
    "merge_coreferent",
    "merge_role_variants",
    "normalise",
    "merge_variants",
    "type_hint",
]
