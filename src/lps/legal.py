"""What a statutory citation is, in one place.

The acts come from `legal.statute_acts` in config.yaml, because which acts a firm
cites is jurisdiction-specific and a developer will change it. The shape of a
citation - "§ 4 KSchG", "§§ 626 Abs. 1 BGB" - is the corpus's own grammar, so it
stays in code next to the acts it is built from.

Masking, the citation whitelist check, the lock heuristic and the offline provider
all read these, so a new act is added once.
"""

from __future__ import annotations

import re

from lps.settings import setting

STATUTE_ACTS: tuple[str, ...] = tuple(setting("legal.statute_acts"))
ACTS = "|".join(re.escape(act) for act in STATUTE_ACTS)

# A section reference: one or two section marks, a number, an optional paragraph,
# then the act it belongs to.
STATUTE = re.compile(r"§{1,2}\s?\d+(?:\s*Abs\.\s*\d+)?\s+[A-Za-zÄÖÜäöü]+")
# An act named on its own, without a section.
ACT_ACRONYM = re.compile(rf"\b(?:{ACTS})\b")
# A line reads as fixed legal language if it cites anything at all.
LEGAL_LANGUAGE = re.compile(rf"§|{ACTS}")
# A citation with everything between the mark and the act, for reading a claimed
# statute back out of drafted prose.
STATUTE_IN_TEXT = re.compile(rf"§+\s?[\w\s.]*?(?:{ACTS})")
