"""Every data structure that crosses a component boundary.

Split by lifecycle stage:

  documents   - what the deterministic parser produces from a source document.
  template    - what the system learns and stores. The central artifact.
  agents      - agent inputs and outputs, validated before they affect anything.
  generation  - case intake and rendered output.
  validation  - results of the deterministic checks.
  feedback    - what a lawyer's edits become.
"""

from __future__ import annotations

from lps.schemas.agents import (
    CritiqueResult,
    DocAnnotation,
    DraftedSpan,
    Finding,
    SectionAnnotation,
    SectionRole,
    SourceAnomaly,
    SynthesisResult,
)
from lps.schemas.conflicts import ConflictEvent
from lps.schemas.documents import DocLine, ParsedDoc, Section
from lps.schemas.feedback import Amendment, EditAttribution
from lps.schemas.generation import CaseFacts, ProvenanceEntry, RenderedDoc
from lps.schemas.template import (
    Block,
    Example,
    FixedSpan,
    GeneratedSpan,
    Invariant,
    ListShape,
    SectionSpec,
    SlotLine,
    SourceRef,
    StyleProfile,
    Support,
    Template,
    TitleVariant,
    VariableSpec,
    VariableType,
)
from lps.schemas.validation import CheckResult, ValidationReport

__all__ = [
    "Amendment",
    "Block",
    "CaseFacts",
    "CheckResult",
    "ConflictEvent",
    "CritiqueResult",
    "DocAnnotation",
    "DocLine",
    "DraftedSpan",
    "EditAttribution",
    "Example",
    "Finding",
    "FixedSpan",
    "GeneratedSpan",
    "Invariant",
    "ParsedDoc",
    "ProvenanceEntry",
    "RenderedDoc",
    "ListShape",
    "Section",
    "SectionAnnotation",
    "SourceAnomaly",
    "SectionRole",
    "SectionSpec",
    "SlotLine",
    "SourceRef",
    "StyleProfile",
    "Support",
    "SynthesisResult",
    "Template",
    "TitleVariant",
    "ValidationReport",
    "VariableSpec",
    "VariableType",
]
