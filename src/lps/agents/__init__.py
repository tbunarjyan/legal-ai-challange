"""The four LLM agents, and nothing else.

Everything else in this package is deterministic code. Each agent below exists
because a plain function provably cannot do its job:

  annotator   - labels a section's semantic role.
  synthesiser - names detected values, types them, writes drafting instructions
                and picks a canonical phrasing among observed variants.
  drafter     - writes prose from bullet facts.
  critic      - spots claims the case facts do not support.

Deliberately not agents: parsing, alignment, slot detection, orchestration, slot
filling, arithmetic and date validation, template storage and diffing.
"""

from __future__ import annotations

from lps.agents.annotator import annotate
from lps.agents.context import AgentContext
from lps.agents.critic import critique
from lps.agents.drafter import draft
from lps.agents.synthesizer import synthesize

__all__ = ["AgentContext", "annotate", "critique", "draft", "synthesize"]
