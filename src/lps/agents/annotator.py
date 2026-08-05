"""Labels each section with a semantic role from a closed set.

Exists because string similarity mis-clusters exactly the interesting cases:
dps_005's "Performance and Contributions" shares no words with the sections that
play the same role elsewhere, and "Expert Witnesses" shares none with "Witness
List".
"""

from __future__ import annotations

from lps.agents.context import AgentContext
from lps.schemas import DocAnnotation, ParsedDoc
from lps.settings import setting

MAX_LINES_PER_SECTION: int = int(setting("agents.max_lines_per_section"))


def annotate(ctx: AgentContext, doc: ParsedDoc) -> DocAnnotation:
    payload = {
        "doc_id": doc.doc_id,
        "doc_type": doc.doc_type,
        "sections": [
            {
                "key": section.key,
                "title": section.title,
                "level": section.level,
                "lines": section.texts()[:MAX_LINES_PER_SECTION],
            }
            for section in doc.sections
        ],
    }
    return ctx.call("annotator", payload, DocAnnotation)
