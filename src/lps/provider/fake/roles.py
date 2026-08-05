"""One handler per agent role, answering from the structured payload."""

from __future__ import annotations

from lps.legal import STATUTE_IN_TEXT
from lps.provider.fake.rules import (
    DATE,
    INSTRUCTIONS,
    MONEY,
    POSITIONAL,
    label,
    normalise,
    numbered,
    resolve_name,
    section_of,
    section_role,
)


def annotator(payload: dict) -> dict:
    sections = []
    for section in payload.get("sections", []):
        protected = [line for line in section.get("lines", []) if "§" in line]
        sections.append(
            {
                "section_key": section.get("key", ""),
                "role": section_role(str(section.get("title", "")), str(section.get("key", ""))),
                "protected_candidates": protected[:3],
                "anomalies": [],
            }
        )
    return {"doc_id": payload.get("doc_id", ""), "sections": sections}


def synthesizer(payload: dict) -> dict:
    names, types = _name_variables(payload)
    derivations = {}
    if "severance_amount" in types and "monthly_salary" in types:
        derivations["severance_amount"] = "6 * monthly_salary"

    instructions: dict[str, str] = {}
    constraints: dict[str, list[str]] = {}
    locked: list[str] = []
    canonical: dict[str, str] = {}

    for section in payload.get("sections", []):
        section_id = section["section_id"]
        role = section.get("role", "other")

        if section.get("generated_lines"):
            instructions[section_id] = INSTRUCTIONS.get(
                role, f"Write the {section.get('title', section_id)} content from the supplied case facts."
            )
            constraints[section_id] = [
                "Use only facts present in the supplied case facts.",
                "Match the sentence style of the exemplars.",
            ] + [f"Cite {statute.strip()} verbatim." for statute in _statutes(section)]

        for candidate in section.get("fixed_candidates", []):
            variants = candidate["variants"]
            canonical[candidate["element_id"]] = variants[0]
            full_support = candidate.get("support", 0) == payload.get("document_count", 0)
            if "§" in variants[0] or (full_support and len(variants) == 1):
                locked.append(candidate["element_id"])

    return {
        "variable_names": names,
        "variable_types": types,
        "derivations": derivations,
        "section_instructions": instructions,
        "section_constraints": constraints,
        "locked_element_ids": locked,
        "canonical_phrases": canonical,
    }


def drafter(payload: dict) -> dict:
    """Deterministic stand-in for prose.

    Narrative addressed to this element is quoted; otherwise only the first gap in
    a section restates the section's facts, so the rest come back empty instead of
    repeating their neighbours. A real model reads `surrounding_context` and writes;
    this one only has to be predictable and non-duplicating.
    """
    facts: dict[str, str] = payload.get("case_facts", {})
    element_id = str(payload.get("element_id", ""))
    context: dict = payload.get("surrounding_context") or {}
    used: list[str] = []
    lines: list[str] = []

    for key in (element_id, f"{element_id.split('.')[0]}_narrative"):
        if facts.get(key):
            used.append(key)
            lines.extend(str(facts[key]).strip().splitlines())
            break

    if not lines and context.get("gap_index", 0) == 0:
        for name in payload.get("required_inputs", []):
            value = facts.get(name)
            if value:
                used.append(name)
                lines.append(f"- {label(name)}: {value}")
        for key in ("circumstances", "narrative", "background"):
            if facts.get(key):
                used.append(key)
                lines.append(f"- {facts[key]}")

    return {"element_id": element_id, "text": "\n".join(lines), "facts_used": used}


def critic(payload: dict) -> dict:
    fact_text = " ".join(str(value) for value in payload.get("case_facts", {}).values())
    findings = []
    for span in payload.get("spans", []):
        text = span.get("text", "")
        for token in sorted(set(MONEY.findall(text)) | set(DATE.findall(text))):
            if normalise(token) not in normalise(fact_text):
                findings.append(
                    {
                        "element_id": span.get("element_id"),
                        "kind": "unsupported_fact",
                        "severity": "blocker",
                        "evidence": f"'{token}' does not appear in the supplied case facts.",
                        "suggested_fix": "Remove the value or add it to the case facts.",
                    }
                )
    return {"findings": findings}


HANDLERS = {
    "annotator": annotator,
    "synthesizer": synthesizer,
    "drafter": drafter,
    "critic": critic,
}


def _name_variables(payload: dict) -> tuple[dict[str, str], dict[str, str]]:
    names: dict[str, str] = {}
    types: dict[str, str] = {}
    # section -> name -> the line pattern it was first seen in.
    seen_in_section: dict[str, dict[str, str]] = {}

    for variable in payload.get("variables", []):
        induced = variable["induced_name"]
        hint = variable.get("type_hint", "text")
        context = str(variable.get("context", ""))
        resolved = induced

        if POSITIONAL.search(induced):
            # Where coreference proved one value is stated several ways, any of those
            # sentences may be the one these crude rules can read.
            contexts = [context, *variable.get("also_appears_in", [])]
            matched = next((name for name in map(_named(hint), contexts) if name), None)
            if matched:
                resolved = _disambiguate(matched, context, section_of(induced), seen_in_section, names)

        names[induced] = resolved
        types[resolved] = hint

    return names, types


def _named(hint: str):
    return lambda context: resolve_name(str(context), hint)


def _disambiguate(
    name: str,
    context: str,
    section: str,
    seen_in_section: dict[str, dict[str, str]],
    names: dict[str, str],
) -> str:
    """Decide whether a repeated name is one value or several.

    Two different sentences that both talk about the termination date mean the
    same date, so they share a name. The same sentence repeated inside a section
    is a structural repeat, like the three consecutive subtotal lines, so each
    occurrence gets its own numbered field.
    """
    seen = seen_in_section.setdefault(section, {})
    if name not in seen:
        seen[name] = context
        return name
    if seen[name] != context:
        return name
    return numbered(name, set(names.values()))


def _statutes(section: dict) -> list[str]:
    return sorted(
        {
            statute
            for candidate in section.get("fixed_candidates", [])
            for statute in STATUTE_IN_TEXT.findall(candidate["variants"][0])
        }
    )
