"""Learning from the lawyer's edits.

  attribution - which template element produced the text that was changed.
  amendments  - what that change becomes, and when it is allowed to alter the
                firm's template.
"""

from __future__ import annotations

from lps.feedback.amendments import PROMOTION_THRESHOLD, promote_amendments, record_feedback
from lps.feedback.attribution import attribute_edits

__all__ = ["PROMOTION_THRESHOLD", "attribute_edits", "promote_amendments", "record_feedback"]
