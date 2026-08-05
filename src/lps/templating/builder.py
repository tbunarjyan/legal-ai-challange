"""Assemble a Template from deterministic induction plus the synthesiser's naming."""

from __future__ import annotations

from datetime import datetime

from lps.induction import Induction, SectionCluster, VariableCandidate, normalise
from lps.settings import setting
from lps.schemas import (
    Example,
    FixedSpan,
    SectionSpec,
    SlotLine,
    StyleProfile,
    Support,
    SynthesisResult,
    Template,
    TitleVariant,
    VariableSpec,
)
from lps.templating.blocks import build_fixed, build_generated, build_slot
from lps.templating.candidates import iter_candidates
from lps.templating.derived import mark_computed
from lps.templating.invariants import build_invariants

POSITION_SCALE: int = int(setting("templating.position_scale"))


def build_template(
    induction: Induction,
    synthesis: SynthesisResult,
    *,
    template_id: str,
    version: int = 1,
    parent_version: int | None = None,
) -> Template:
    total = induction.total
    name_map = build_name_map(induction, synthesis)
    variables = build_variables(induction, synthesis, name_map, total)
    sections = [
        build_section(cluster, synthesis, name_map, total, induction.protected_lines)
        for cluster in induction.clusters
    ]
    require_substituted(sections, variables)
    mark_computed(sections, variables)
    style = build_style(induction, sections)
    invariants = build_invariants(induction, synthesis, variables, sections, style)

    return Template(
        template_id=template_id,
        doc_type=induction.doc_type,
        version=version,
        parent_version=parent_version,
        status="draft",
        learned_from=list(induction.doc_ids),
        created_at=datetime.now().isoformat(timespec="seconds"),
        variables=variables,
        sections=sections,
        invariants=invariants,
        style=style,
    )


def require_substituted(
    sections: list[SectionSpec], variables: dict[str, VariableSpec]
) -> None:
    """A value that a required line substitutes is required, whatever its support.

    The two thresholds disagree by construction: a line is required when a majority
    of the corpus wrote it, a variable was called required only when every document
    supplied a value for it. A value in the gap is one that a line the template
    always writes needs and nothing asks for. The dismissal notice date is in four
    filings of five, so the exhibit line that renders it is required and the date was
    not, the intake never asked, and the filing went out reading "B. Dismissal Notice
    dated {notice_date}".
    """
    for section in sections:
        for block in section.content:
            if not isinstance(block, SlotLine) or block.presence != "required":
                continue
            for name in block.variables:
                spec = variables.get(name)
                if spec is not None:
                    spec.required = True


def build_name_map(induction: Induction, synthesis: SynthesisResult) -> dict[str, str]:
    """Induced placeholder -> the name the template will use.

    Coreference already folded the candidates the documents proved were one value,
    so the folded names have no candidate of their own left for the synthesiser to
    have named. The lines still carry them, and they resolve through the candidate
    that absorbed them.
    """
    name_map = {
        induced: synthesis.variable_names.get(induced, induced) for induced in induction.variables
    }
    for member, canonical in induction.aliases.items():
        name_map[member] = name_map.get(canonical, canonical)
    return name_map


def build_variables(
    induction: Induction, synthesis: SynthesisResult, name_map: dict[str, str], total: int
) -> dict[str, VariableSpec]:
    """One spec per meaningful name, with every observed example behind it.

    Several induced placeholders can still map onto one name here: coreference only
    merges what the documents prove, and the synthesiser may additionally judge two
    values to be one. Where that judgement contradicts a document, it is refused
    rather than applied, because the alternative is a template that quietly renders
    one value into two sentences that needed two.
    """
    specs: dict[str, VariableSpec] = {}
    values: dict[str, dict[str, str]] = {}  # name -> doc_id -> the value that document gave

    for induced in _widest_first(induction.variables):
        candidate = induction.variables[induced]
        proposed = name_map[induced]
        contradicted = _contradicts(values.get(proposed, {}), candidate)
        name = _numbered(proposed, specs) if contradicted else proposed
        name_map[induced] = name

        if name not in specs:
            specs[name] = VariableSpec(
                name=name,
                type=synthesis.variable_types.get(name, candidate.type_hint),  # type: ignore[arg-type]
                derivation=synthesis.derivations.get(name),
                split_from=proposed if contradicted else None,
            )
            values[name] = {}

        for example in candidate.examples:
            values[name].setdefault(example.doc_id, example.value)

    for name, spec in specs.items():
        spec.examples = [Example(doc_id=doc_id, value=value) for doc_id, value in values[name].items()]
        # Required only when every source document supplied it.
        spec.required = len(values[name]) == total
        if spec.derivation:
            spec.note = "Derived value: the intake form pre-fills it, the lawyer can override."

    return specs


def _widest_first(candidates: dict[str, VariableCandidate]) -> list[str]:
    """Candidates in order of how much evidence backs them.

    It decides who keeps a contested name: the best-attested value holds it and the
    one the documents contradict is the one moved aside.
    """
    return sorted(candidates, key=lambda name: (-len(candidates[name].examples), name))


def _contradicts(claimed: dict[str, str], candidate: VariableCandidate) -> bool:
    """True when a document already gave this name a different value.

    Normalised the same way coreference compares values, so the two layers cannot
    disagree about what counts as a different value.
    """
    return any(
        example.doc_id in claimed and normalise(claimed[example.doc_id]) != normalise(example.value)
        for example in candidate.examples
    )


def _numbered(name: str, specs: dict[str, VariableSpec]) -> str:
    index = 2
    while f"{name}_{index}" in specs:
        index += 1
    return f"{name}_{index}"


def build_section(
    cluster: SectionCluster,
    synthesis: SynthesisResult,
    name_map: dict[str, str],
    total: int,
    protected: set[str] | None = None,
) -> SectionSpec:
    support = Support(count=len(cluster.doc_ids), total=total)
    partial = support.count < total

    content = []
    for candidate in iter_candidates(cluster):
        if candidate.kind == "fixed":
            content.append(build_fixed(candidate, synthesis, total, protected))
        elif candidate.kind == "slot":
            content.append(build_slot(candidate, cluster, name_map, total))
        else:
            content.append(build_generated(candidate, cluster, synthesis, name_map, total))

    return SectionSpec(
        section_id=cluster.section_id,
        canonical_title=cluster.canonical_title,
        title_variants=[
            TitleVariant(text=text, support=Support(count=count, total=total))
            for text, count in cluster.titles.most_common()
        ],
        presence="optional" if partial else "required",
        support=support,
        order_index=int(cluster.position * POSITION_SCALE),
        level=cluster.level,
        numbering=cluster.numbering,
        needs_review=partial,
        content=content,
    )


def build_style(induction: Induction, sections: list[SectionSpec]) -> StyleProfile:
    relief_titles = [
        block.text
        for section in sections
        for block in section.content
        if isinstance(block, FixedSpan) and "Relief:" in block.text
    ]
    return StyleProfile(
        document_title=induction.document_title,
        header_fields=induction.header_fields,
        labels=induction.labels,
        section_order=[section.section_id for section in sections],
        list_shapes=induction.list_shapes,
        relief_group_titles=relief_titles,
        known_statutes=induction.known_statutes,
    )
