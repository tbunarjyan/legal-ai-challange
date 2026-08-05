"""Building one template block from one candidate.

Division of labour, enforced here: structure, support counts and sources come
from evidence and are not negotiable. The synthesiser contributes names, types,
drafting instructions and a choice among observed phrasings, and even that choice
is checked against the sources before it is accepted.
"""

from __future__ import annotations

import re

from lps.induction import MAJORITY_SUPPORT, MIN_SHARED_SUPPORT, SectionCluster, induced_name
from lps.schemas import (
    FixedSpan,
    GeneratedSpan,
    SlotLine,
    Support,
    SynthesisResult,
)
from lps.legal import LEGAL_LANGUAGE
from lps.settings import setting
from lps.templating.candidates import Candidate
from lps.templating.derived import classify_arithmetic

PLACEHOLDER = re.compile(r"\{([^}]+)\}")
MAX_EXEMPLARS: int = int(setting("templating.max_block_exemplars"))


def build_fixed(
    candidate: Candidate, synthesis: SynthesisResult, total: int, protected: set[str] | None = None
) -> FixedSpan:
    group = candidate.groups[0]
    variants = group.variants()
    proposed = synthesis.canonical_phrases.get(candidate.element_id)
    # Evidence beats model opinion: a phrasing the synthesiser did not observe is
    # discarded in favour of the most frequent one actually in the corpus.
    text = proposed if proposed in variants else group.dominant_raw()

    full_support = candidate.support == total
    locked = _locked(candidate.element_id, text, synthesis, protected or set(), full_support)

    return FixedSpan(
        element_id=candidate.element_id,
        text=text,
        protection="locked" if locked else "preferred",
        presence=presence(candidate.support, total),
        support=Support(count=candidate.support, total=total),
        sources=group.sources,
        variants=variants,
        needs_review=len(variants) > 1 and not full_support,
    )


def _locked(
    element_id: str, text: str, synthesis: SynthesisResult, protected: set[str], full_support: bool
) -> bool:
    """Two ways in, one bar to clear.

    The synthesiser proposes locks from the induction, and the annotator flags
    lines while reading the filings themselves. Either can raise the question, but
    neither is taken on its own word: a lock is a claim that the firm always writes
    this line, so the text still has to read as legal language or be carried by
    every filing. Where they disagree, the corpus settles it, and `annotator_locks`
    reports the case so the disagreement is visible rather than absorbed.
    """
    proposed = element_id in synthesis.locked_element_ids or text.strip() in protected
    return proposed and (bool(LEGAL_LANGUAGE.search(text)) or full_support)


def annotator_locks(
    template, synthesis: SynthesisResult, protected: set[str]
) -> list[tuple[str, str]]:
    """Spans locked on the annotator's reading that the synthesiser did not propose."""
    return [
        (block.element_id, block.text)
        for _, block in template.blocks()
        if isinstance(block, FixedSpan)
        and block.protection == "locked"
        and block.element_id not in synthesis.locked_element_ids
        and block.text.strip() in protected
    ]


def presence(support: int, total: int) -> str:
    """Majority support means the firm's default wording; below that, opt-in.

    A line one filing out of five contains is real, but it is that case's wording,
    not the firm's standard. Rendering it by default is how a template ends up
    stating the same heading twice with two different numbers.
    """
    ratio = support / total if total else 0.0
    return "required" if ratio >= MAJORITY_SUPPORT else "optional"


def build_slot(
    candidate: Candidate, cluster: SectionCluster, name_map: dict[str, str], total: int
) -> SlotLine:
    group = candidate.groups[0]
    pattern = rewrite_placeholders(group.masked, cluster.section_id, group.index, name_map)
    # Alternates carry the same placeholders as the winner - both passes that record
    # one require the placeholder sets to match - so they name the same variables.
    variants = [
        rewrite_placeholders(alternate, cluster.section_id, group.index, name_map)
        for alternate in group.alternates
    ]
    return SlotLine(
        element_id=candidate.element_id,
        pattern=pattern,
        variants=[variant for variant in dict.fromkeys(variants) if variant != pattern],
        variables=sorted(set(PLACEHOLDER.findall(pattern))),
        presence=presence(candidate.support, total),
        support=Support(count=candidate.support, total=total),
        sources=group.sources,
        computes=classify_arithmetic(pattern),
    )


def build_generated(
    candidate: Candidate,
    cluster: SectionCluster,
    synthesis: SynthesisResult,
    name_map: dict[str, str],
    total: int,
) -> GeneratedSpan:
    exemplars = [group.sources[0] for group in candidate.groups if group.sources][:MAX_EXEMPLARS]
    instruction = synthesis.section_instructions.get(
        cluster.section_id,
        f"Write the {cluster.canonical_title} content for this case, following the style exemplars.",
    )
    constraints = synthesis.section_constraints.get(
        cluster.section_id, ["Use only facts present in the supplied case facts."]
    )
    return GeneratedSpan(
        element_id=candidate.element_id,
        instruction=instruction,
        required_inputs=section_variables(cluster, name_map),
        constraints=constraints,
        style_exemplars=exemplars,
        support=Support(count=candidate.support, total=total),
    )


def section_variables(cluster: SectionCluster, name_map: dict[str, str]) -> list[str]:
    """Named variables this section's shared lines use, as drafting inputs."""
    return sorted(
        {
            name_map.get(induced_name(cluster.section_id, group.index, placeholder), placeholder)
            for group in cluster.groups
            if group.support >= MIN_SHARED_SUPPORT
            for placeholder in group.placeholders
        }
    )


def rewrite_placeholders(
    masked: str, section_id: str, group_index: int, name_map: dict[str, str]
) -> str:
    """Swap induced placeholder names for the synthesiser's meaningful ones."""

    def replace(match: re.Match) -> str:
        placeholder = match.group(1)
        induced = induced_name(section_id, group_index, placeholder)
        return "{%s}" % name_map.get(induced, placeholder)

    return PLACEHOLDER.sub(replace, masked)
