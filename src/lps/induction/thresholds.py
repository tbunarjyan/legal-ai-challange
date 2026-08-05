"""Tunable thresholds for pattern detection, read from config.yaml.

These come from an N=5 / N=3 corpus, so they are parameters rather than
constants; `lps eval` reports the effect of changing them. The reasoning behind
each number is written next to it in the configuration file.
"""

from __future__ import annotations

from lps.settings import setting

NEAR_MATCH_RATIO: float = float(setting("induction.near_match_ratio"))
MIN_SHARED_SUPPORT: int = int(setting("induction.min_shared_support"))
MAX_EXEMPLARS: int = int(setting("induction.max_exemplars"))
VARIANT_SIMILARITY: float = float(setting("induction.variant_similarity"))
MAJORITY_SUPPORT: float = float(setting("induction.majority_support"))
