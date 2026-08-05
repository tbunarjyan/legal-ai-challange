"""One future template block, before the synthesiser has named anything.

Both the synthesiser payload and the template builder walk the clusters through
`iter_candidates`, so the element ids the agent is asked to name are exactly the
ids that end up in the template.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from lps.induction import MIN_SHARED_SUPPORT, LineGroup, SectionCluster


@dataclass
class Candidate:
    element_id: str
    kind: str  # "fixed" | "slot" | "generated"
    groups: list[LineGroup] = field(default_factory=list)

    @property
    def support(self) -> int:
        docs: set[str] = set()
        for group in self.groups:
            docs.update(group.raw_by_doc)
        return len(docs)


def classify(group: LineGroup) -> str:
    if group.support < MIN_SHARED_SUPPORT:
        return "generated"
    return "slot" if group.placeholders else "fixed"


def iter_candidates(cluster: SectionCluster) -> list[Candidate]:
    """Ordered blocks for one section, merging runs of case-specific lines.

    Merging consecutive generated lines keeps interleaving intact: a section that
    alternates between a shared item title and case-specific bullets comes out
    the same way.
    """
    candidates: list[Candidate] = []
    for group in cluster.groups:
        kind = classify(group)
        if kind == "generated" and candidates and candidates[-1].kind == "generated":
            candidates[-1].groups.append(group)
            continue
        candidates.append(Candidate(element_id="", kind=kind, groups=[group]))

    for index, candidate in enumerate(candidates):
        candidate.element_id = f"{cluster.section_id}.{index:02d}"
    return candidates
