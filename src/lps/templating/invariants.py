"""The invariant list a template carries.

Four invariants are structural and always present. The rest are learned: a date
ordering only becomes an invariant if every source document agrees with it, and
`money_subtotals` is attached only to a document type that itemises amounts.
"""

from __future__ import annotations

from datetime import datetime

from lps.induction import Induction
from lps.schemas import Invariant, SectionSpec, StyleProfile, Support, SynthesisResult, VariableSpec
from lps.validation import parse_date

ALWAYS = [
    Invariant(
        id="locked_spans",
        check="locked_spans",
        severity="blocker",
        description="Locked legal language is reproduced byte for byte.",
    ),
    Invariant(
        id="required_slots",
        check="required_slots",
        severity="blocker",
        description="Every required value is supplied and substituted.",
    ),
    Invariant(
        id="statute_whitelist",
        check="statute_whitelist",
        severity="blocker",
        description="No statute appears that the learned corpus did not contain.",
    ),
    Invariant(
        id="no_repeated_content",
        check="no_repeated_content",
        severity="blocker",
        description="No drafted passage restates a template line or another passage.",
    ),
]


def build_invariants(
    induction: Induction,
    synthesis: SynthesisResult,
    variables: dict[str, VariableSpec],
    sections: list[SectionSpec],
    style: StyleProfile,
) -> list[Invariant]:
    invariants = [invariant.model_copy(deep=True) for invariant in ALWAYS]

    sequence = derive_date_order(variables)
    if len(sequence) >= 2:
        invariants.append(
            Invariant(
                id="date_order",
                check="date_order",
                params={"sequence": ",".join(sequence)},
                severity="blocker",
                description="Case dates run in the order observed in every source document.",
                support=Support(count=induction.total, total=induction.total),
            )
        )

    if has_subtotals(induction):
        invariants.append(
            Invariant(
                id="money_subtotals",
                check="money_subtotals",
                severity="blocker",
                description="Itemised amounts sum to their subtotals, and subtotals to the total.",
            )
        )

    for target, expression in synthesis.derivations.items():
        if target in variables:
            invariants.append(
                Invariant(
                    id=f"derivation_{target}",
                    check="derivation",
                    params={"target": target, "expr": expression},
                    severity="warning",
                    description=f"{target} usually equals {expression} in this firm's filings.",
                )
            )

    for shape in style.list_shapes:
        invariants.append(
            Invariant(
                id=shape.id,
                check="item_count",
                params={"pattern": shape.pattern, "expected": str(shape.count), "section": shape.section_id},
                severity="warning",
                description=(
                    f"Every source document writes {shape.count} item(s) of this shape "
                    f"in {shape.section_id}."
                ),
                support=Support(count=induction.total, total=induction.total),
            )
        )

    return invariants


def has_subtotals(induction: Induction) -> bool:
    return any("Subtotal" in group.masked for cluster in induction.clusters for group in cluster.groups)


def derive_date_order(variables: dict[str, VariableSpec]) -> list[str]:
    """Learn the chronological order of the date fields from the corpus.

    Ordering is taken from the document that supplies the most dates and then
    verified against every other document. If any document disagrees, no
    invariant is emitted rather than guessing one.
    """
    date_names = [name for name, spec in variables.items() if spec.type == "date"]
    if len(date_names) < 2:
        return []

    by_doc: dict[str, dict[str, datetime]] = {}
    for name in date_names:
        for example in variables[name].examples:
            parsed = parse_date(example.value)
            if parsed:
                by_doc.setdefault(example.doc_id, {})[name] = parsed

    if not by_doc:
        return []

    reference = by_doc[max(by_doc, key=lambda doc_id: len(by_doc[doc_id]))]
    if len(reference) < 2:
        return []
    sequence = sorted(reference, key=lambda name: reference[name])

    for values in by_doc.values():
        present = [name for name in sequence if name in values]
        for earlier, later in zip(present, present[1:]):
            if values[earlier] > values[later]:
                return []
    return sequence
