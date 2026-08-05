"""Choosing the variant threshold by measurement instead of by taste.

The variant pass folds two differently-worded lines into one template element when
they score above a threshold. Any number written into `config.yaml` by hand is a
guess, and a guess in this position is not harmless in either direction: too high
leaves one clause in the template twice, too low merges two clauses into one and
the second is silently dropped from every document the template writes.

So the threshold is swept. For each candidate value the whole corpus is learned
leave-one-out and the held-out filings are measured, which is the same protocol
`lps eval` uses and the only honest one available at this corpus size.

Three numbers decide it:

  line recall - the share of the unseen filing's lines the template reproduces.
  collisions  - held-out lines that matched an element another line of the same
                document already matched, counted only on elements the variant pass
                merged. An element is written once, so this is what it looks like
                from outside when two clauses were conflated into one.
  defects     - blockers and warnings raised when the example case is generated
                from the template. Recall measures reading; this measures writing,
                and a threshold can be good at one and bad at the other. Raising the
                threshold from 0.35 to 0.40 breaks up the three wordings of one
                exhibit line, whose weakest pair scores 0.369; support falls from
                three documents to two, under the majority line, so the element turns
                optional and five exhibits vanish from every document the template
                writes. Line recall does not move, because the unseen filing is still
                read exactly as well as before, and slot recall *improves* - the
                element that stopped being required stopped being counted. The
                item-count invariant catches it immediately.

Held-out slot recall is reported but is deliberately not what decides it, because
it is not comparable across thresholds. Merging two elements unions the documents
that support them, which can carry the result over the majority line and turn an
optional element into a required one. Required elements are slot recall's
denominator, so lowering the threshold moves the denominator, and the resulting
curve says more about how many clauses became mandatory than about how well the
template read the filing. Line recall is measured against the held-out document's
own lines, which no threshold can change.

The rule implemented in `best` is therefore lexicographic: fewest checks failed,
then fewest collisions, then best line recall, then the highest threshold - the least
merging that earns the recall, since a merge that buys nothing is still a merge that
can be wrong on the next corpus.

Fewest rather than none, because a failure is not always the threshold's doing and
demanding zero risks returning nothing at all. On this corpus one value does reach
zero - 0.35, uniquely, over a ten-step sweep - with the failures either side of it
being different failures: below, a damages schedule folds two line items together;
above, the exhibit list loses its majority.

This is not automatic tuning. It prints a table, `best` reads a value off it, and a
human writes that value into the configuration file with the sweep recorded in
docs/evaluation.md. A corpus of eight documents does not support more than that.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from lps.config import Config
from lps.evaluation.holdout import leave_one_out
from lps.evaluation.report import HoldoutResult
from lps.evaluation.runner import complete_facts
from lps.parsing import load_doc_type
from lps.pipeline import generate, learn
from lps.provider import Cache
from lps.schemas import CaseFacts, SlotLine, Template
from lps.storage import NullCache, Store

# The sweep runs one full leave-one-out per step per document type, so the step is
# coarse enough to finish and fine enough to find an edge that matters. Cosine never
# exceeds 1, so the last step merges nothing and is the baseline the pass has to beat.
NO_MERGING: float = 1.01
DEFAULT_STEPS: tuple[float, ...] = (
    0.20,
    0.30,
    0.40,
    0.50,
    0.60,
    0.70,
    0.80,
    0.90,
    NO_MERGING,
)


@dataclass
class Point:
    """What one threshold did, on one document type."""

    doc_type: str
    threshold: float
    slot_recall: float
    line_recall: float
    type_conformance: float
    collisions: list[str] = field(default_factory=list)
    elements: int = 0
    variants: int = 0
    # Slot lines the corpus supports well enough to call required. Merging two
    # phrasings unions the documents behind them, so this rises as the threshold
    # falls, and a clause that stops being required stops being written at all
    # unless the lawyer asks for it by name.
    required: int = 0
    # Checks the generated example case failed, and why, or empty when no case facts
    # were supplied for this document type and writing went unmeasured.
    defects: list[str] = field(default_factory=list)
    # Invariants the template claims. Reported next to the defects because failures
    # alone are a gameable objective: a template that asserts nothing fails nothing,
    # and merging can dissolve the corpus agreement an invariant rests on. On this
    # corpus it reads the other way - merging nothing claims one invariant fewer than
    # any merging threshold, because a pattern the corpus only agrees on once its
    # wordings are one pattern is a pattern it does not agree on.
    invariants: int = 0

    @property
    def safe(self) -> bool:
        return not self.collisions and not self.defects

    def as_dict(self) -> dict:
        return {
            "doc_type": self.doc_type,
            "threshold": self.threshold,
            "slot_recall": round(self.slot_recall, 4),
            "line_recall": round(self.line_recall, 4),
            "type_conformance": round(self.type_conformance, 4),
            "collisions": self.collisions,
            "elements": self.elements,
            "variants": self.variants,
            "required": self.required,
            "defects": self.defects,
            "invariants": self.invariants,
        }


@dataclass
class Sweep:
    points: list[Point] = field(default_factory=list)

    def thresholds(self) -> list[float]:
        return sorted({point.threshold for point in self.points})

    def at(self, threshold: float) -> list[Point]:
        return [point for point in self.points if point.threshold == threshold]

    def safe_at(self, threshold: float) -> bool:
        """Nothing failed anywhere. Reported, but `best` does not require it."""
        return all(point.safe for point in self.at(threshold))

    def defects_at(self, threshold: float) -> int:
        return sum(len(point.defects) for point in self.at(threshold))

    def collisions_at(self, threshold: float) -> int:
        return sum(len(point.collisions) for point in self.at(threshold))

    def recall_at(self, threshold: float) -> float:
        """Mean held-out line recall, the one measure a threshold cannot redefine."""
        points = self.at(threshold)
        return sum(point.line_recall for point in points) / len(points) if points else 0.0

    def best(self) -> float | None:
        """Fewest defects, then fewest collisions, then best recall, then merge least."""
        if not self.points:
            return None
        return max(
            self.thresholds(),
            key=lambda value: (
                -self.defects_at(value),
                -self.collisions_at(value),
                round(self.recall_at(value), 4),
                value,
            ),
        )

    def as_dict(self) -> dict:
        best = self.best()
        return {
            "steps": self.thresholds(),
            "best": best,
            "points": [point.as_dict() for point in self.points],
        }


def sweep(
    doc_types: list[str],
    *,
    config: Config,
    facts: dict[str, CaseFacts] | None = None,
    cache: Cache | None = None,
    steps: tuple[float, ...] = DEFAULT_STEPS,
) -> Sweep:
    """Learn every corpus at every threshold, then read the unseen filings and write.

    Pass `facts` per document type to have writing measured too. Without them the
    sweep only reports recall, which is the half of the question that missed the
    exhibit list.
    """
    cache = cache or NullCache()
    facts = facts or {}
    result = Sweep()

    for doc_type in doc_types:
        docs = load_doc_type(config.corpus_dir, doc_type)
        for threshold in steps:
            with tempfile.TemporaryDirectory(prefix="lps-calibrate-") as tmp:
                store = Store(Path(tmp) / "calibrate.db")
                try:
                    holdouts = leave_one_out(
                        docs,
                        config=config,
                        store=store,
                        cache=cache,
                        variant_threshold=threshold,
                    )
                    # Learned on everything, to count what the shipped template holds
                    # rather than what an N-1 fold happened to hold.
                    full = learn(
                        docs, config=config, store=store, cache=cache, variant_threshold=threshold
                    )
                    point = _point(doc_type, threshold, holdouts, full.template)
                    point.defects = _defects(
                        full.template, facts.get(doc_type), config=config, store=store, cache=cache
                    )
                    result.points.append(point)
                finally:
                    store.close()
    return result


def _point(
    doc_type: str, threshold: float, holdouts: list[HoldoutResult], template: Template
) -> Point:
    slots = [block for _, block in template.blocks() if isinstance(block, SlotLine)]
    return Point(
        doc_type=doc_type,
        threshold=threshold,
        slot_recall=_mean(holdouts, "slot_recall"),
        line_recall=_mean(holdouts, "line_recall"),
        type_conformance=_mean(holdouts, "type_conformance"),
        collisions=sorted({element for result in holdouts for element in result.merged_collisions}),
        elements=len(slots),
        variants=sum(len(slot.variants) for slot in slots),
        required=sum(1 for slot in slots if slot.presence == "required"),
        invariants=len(template.invariants),
    )


def _defects(
    template: Template,
    facts: CaseFacts | None,
    *,
    config: Config,
    store: Store,
    cache: Cache,
) -> list[str]:
    """Every check the example case fails when written from this template."""
    if facts is None:
        return []

    store.templates.save(template)
    store.templates.activate(template.template_id, "calibrate")
    saved = store.templates.get(template.template_id)
    assert saved is not None

    # Variable names come from the synthesiser, so the example file does not
    # necessarily name what this template asks for; the corpus fills the rest.
    clean, _ = complete_facts(saved, facts)
    result = generate(saved, clean, config=config, store=store, cache=cache)
    failed = result.validation.blockers() + result.validation.warnings()
    return [f"{check.check}: {check.message}" for check in failed]


def _mean(holdouts: list[HoldoutResult], attribute: str) -> float:
    values = [getattr(result, attribute) for result in holdouts]
    return sum(values) / len(values) if values else 0.0
