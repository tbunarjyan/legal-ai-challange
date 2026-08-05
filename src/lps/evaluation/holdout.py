"""Leave-one-out evaluation: learn from N-1 filings, measure the one held back.

In-sample coverage says whether the induction worked on the documents it saw. It
cannot say whether the template generalises, because every element was fitted to
those documents. Holding one document out and asking the same questions about it
is the cheapest honest answer available with a corpus this small.
"""

from __future__ import annotations

from lps.config import Config
from lps.induction import VARIANT_SIMILARITY
from lps.pipeline import learn
from lps.provider import Cache
from lps.evaluation.report import HoldoutResult
from lps.schemas import ParsedDoc, SlotLine, Template
from lps.settings import setting
from lps.storage import Store
from lps.templating import LineMatch, LineMatcher
from lps.validation import ACT_ACRONYM, STATUTE, parse_date, parse_money

MIN_CORPUS: int = int(setting("evaluation.min_corpus"))


def leave_one_out(
    docs: list[ParsedDoc],
    *,
    config: Config,
    store: Store,
    cache: Cache,
    variant_threshold: float = VARIANT_SIMILARITY,
) -> list[HoldoutResult]:
    """Learn once per held-out document. The store is expected to be disposable."""
    if len(docs) < MIN_CORPUS:
        return []

    results: list[HoldoutResult] = []
    for held in docs:
        rest = [doc for doc in docs if doc.doc_id != held.doc_id]
        learned = learn(
            rest, config=config, store=store, cache=cache, variant_threshold=variant_threshold
        )
        results.append(measure(learned.template, held))
    return results


def measure(template: Template, doc: ParsedDoc) -> HoldoutResult:
    """Ask of an unseen document: could this template have written it?"""
    matcher = LineMatcher(template)
    lines = [line.text.strip() for section in doc.sections for line in section.lines]
    matches = [matcher.match(line) for line in lines]

    extracted: dict[str, str] = {}
    for match in matches:
        for name, value in match.values.items():
            extracted.setdefault(name, value)

    required_slots = {
        block.element_id
        for _, block in template.blocks()
        if isinstance(block, SlotLine) and block.presence == "required"
    }
    hit_slots = {match.element_id for match in matches if match.kind == "slot"}

    # Party and header fields are parsed into structured maps rather than prose, so
    # a variable this document does supply must be looked for there too.
    structured = dict(doc.metadata)
    for party, fields in doc.parties.items():
        structured.update({f"{party}_{field}": value for field, value in fields.items()})

    required_variables = template.required_variables()
    unfilled = [name for name in required_variables if not extracted.get(name) and not structured.get(name)]

    type_failures = _type_failures(template, extracted)
    unknown = _unknown_citations(template, doc)
    statutes = _statutes(doc)
    collisions = _collisions(lines, matches)
    merged = {
        block.element_id
        for _, block in template.blocks()
        if isinstance(block, SlotLine) and block.variants
    }

    return HoldoutResult(
        doc_id=doc.doc_id,
        learned_from=sorted(template.learned_from),
        line_recall=_ratio(sum(1 for match in matches if match.matched), len(lines)),
        slot_recall=_ratio(len(required_slots & hit_slots), len(required_slots)),
        intake_sufficiency=_ratio(len(required_variables) - len(unfilled), len(required_variables)),
        unfilled=unfilled,
        type_conformance=_ratio(len(extracted) - len(type_failures), len(extracted)),
        type_failures=type_failures,
        citation_recall=_ratio(len(statutes) - len(unknown), len(statutes)),
        unknown_citations=unknown,
        collisions=collisions,
        merged_collisions=sorted(element for element in collisions if element in merged),
    )


def _collisions(lines: list[str], matches: list[LineMatch]) -> list[str]:
    """Elements that two different lines of this document both claim to be.

    A template element is written once, so if an unseen filing has two distinct
    sentences that both match one element, the element is standing for two clauses
    and one of them is lost when the document is rendered.

    Not all of these are the variant pass's doing - a party block whose lines are
    all "Label: {value}" collides however little was merged - which is why the
    subset on merged elements is reported separately and is the one the variant
    threshold is calibrated against.
    """
    claimed: dict[str, set[str]] = {}
    for line, match in zip(lines, matches):
        if match.kind == "slot":
            claimed.setdefault(match.element_id, set()).add(line)
    return sorted(element for element, texts in claimed.items() if len(texts) > 1)


def _type_failures(template: Template, extracted: dict[str, str]) -> list[str]:
    """Values that do not parse as the type the template assigned them.

    A date variable that a real document fills with something unparseable means
    the type was inferred from too few examples, which is worth knowing before a
    date-ordering invariant is trusted.
    """
    failures: list[str] = []
    for name, value in extracted.items():
        spec = template.variables.get(name)
        if spec is None:
            continue
        if spec.type == "date" and parse_date(value) is None:
            failures.append(f"{name}={value!r} is not a date")
        elif spec.type == "money" and parse_money(value) is None:
            failures.append(f"{name}={value!r} is not an amount")
    return failures


def _statutes(doc: ParsedDoc) -> set[str]:
    found: set[str] = set()
    for section in doc.sections:
        for line in section.lines:
            found.update(match.strip() for match in STATUTE.findall(line.text))
            found.update(ACT_ACRONYM.findall(line.text))
    return found


def _unknown_citations(template: Template, doc: ParsedDoc) -> list[str]:
    known = set(template.style.known_statutes)
    return sorted(statute for statute in _statutes(doc) if statute not in known)


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 1.0
