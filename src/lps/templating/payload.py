"""The input the synthesiser agent sees.

Kept deliberately small: structure, support and sources are already decided, so
the agent is shown only what it is being asked to judge.
"""

from __future__ import annotations

from lps.induction import Induction
from lps.settings import setting
from lps.templating.candidates import iter_candidates

MAX_GENERATED_LINES: int = int(setting("templating.max_generated_lines"))
MAX_EXAMPLE_VALUES: int = int(setting("templating.max_example_values"))


def synthesis_payload(induction: Induction) -> dict:
    return {
        "doc_type": induction.doc_type,
        "document_count": induction.total,
        "variables": [_variable(candidate) for candidate in induction.variables.values()],
        "sections": [_section(cluster, induction.total) for cluster in induction.clusters],
    }


def _variable(candidate) -> dict:
    payload = {
        "induced_name": candidate.induced_name,
        "type_hint": candidate.type_hint,
        "context": candidate.context,
        "examples": [example.value for example in candidate.examples[:MAX_EXAMPLE_VALUES]],
    }
    # Only when coreference proved this value is stated in more than one sentence.
    # Seeing all of them is what lets the agent name the field rather than the
    # sentence: three sentences about one dismissal date name it once.
    if len(candidate.contexts) > 1:
        payload["also_appears_in"] = candidate.contexts[1:]
    return payload


def _section(cluster, total: int) -> dict:
    fixed_candidates = []
    generated_lines: list[str] = []

    for candidate in iter_candidates(cluster):
        if candidate.kind == "fixed":
            fixed_candidates.append(
                {
                    "element_id": candidate.element_id,
                    "variants": candidate.groups[0].variants(),
                    "support": candidate.support,
                }
            )
        elif candidate.kind == "generated":
            generated_lines.extend(group.dominant_raw() for group in candidate.groups)

    return {
        "section_id": cluster.section_id,
        "title": cluster.canonical_title,
        "role": cluster.role,
        "support": len(cluster.doc_ids),
        "titles": [{"text": text, "support": count} for text, count in cluster.titles.most_common()],
        "fixed_candidates": fixed_candidates,
        "generated_lines": generated_lines[:MAX_GENERATED_LINES],
    }
