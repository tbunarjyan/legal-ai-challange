"""Recorded resolutions when two parts of the system disagree.

Not agent-to-agent negotiation: a ranked rule (evidence, validators, or a human)
overruled a model. Surfaced so a run can show *why* a synthesis or draft did not
stand. The ranking itself lives in `lps.conflicts`, which is the only place these
are built.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ConflictEvent(BaseModel):
    stage: str = Field(description="Pipeline stage where the resolution was applied.")
    winner: str = Field(description="Who prevailed: lawyer, corpus, validators, pipeline, critic.")
    loser: str = Field(description="Who was overruled: critic, drafter, synthesizer.")
    subject: str = Field(description="Element id, check name, or other subject of the dispute.")
    reason: str = Field(description="Short explanation of the resolution.")
    rank: int = Field(default=0, description="Authority of the winner; 0 is the highest in the system.")
