"""Deciding, from evidence, which variable candidates are one value.

`collect_variables` scopes every positionally detected placeholder to the line it
came from, because "date_1" in two sentences need not mean the same thing. That is
the right default and it over-splits: a dismissal date stated in the background,
restated in the notice sentence and demanded again in the relief is one intake
field, not three. A synthesiser shown the three in isolation names them three
things, and the intake form then asks a lawyer for the same date three times.

Identity is decided here instead of being guessed there. Two candidates are the
same value when all four hold:

  1. they share a type,
  2. their values are equal in every document that supplies both,
  3. that agreement covers at least `min_coreference_docs` documents,
  4. their sentences share an informative word.

Condition 4 is what makes this safe, and it is the reason value equality alone is
not enough. Equal values prove correlation, not identity: in a breach claim the
completion deadline and the date interest runs from coincide in most filings
without being the same field, and merging them would feed one intake value to two
sentences that need two. Requiring a shared word separates "one date said twice"
from "two dates that move together".

Which words count as informative is read off the corpus rather than listed here. A
word most of the shared lines carry - "plaintiff", "defendant" - tells no two of
those lines apart and would license almost any merge, so words that common are
excluded by `max_anchor_line_share`. What survives is the vocabulary specific
enough to mean something: "dismissal", "notice", "damages".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from lps.induction.types import Induction, SectionCluster, VariableCandidate
from lps.settings import setting

MIN_COREFERENCE_DOCS: int = int(setting("induction.min_coreference_docs"))
MIN_ANCHOR_LENGTH: int = int(setting("induction.min_anchor_length"))
MAX_ANCHOR_LINE_SHARE: float = float(setting("induction.max_anchor_line_share"))

WORD = re.compile(r"[a-z]+")
PLACEHOLDER = re.compile(r"\{[^}]*\}")
MARKER = re.compile(r"<<[^>]*>>")

# Function words only. Anything domain-specific is excluded by frequency instead,
# so this list never has to know what the documents are about.
STOPWORDS = frozenset(
    """
    a an and are as at be been being but by for from had has have his her in into is it its
    of on or that the their them then there these this those to was were which who will with
    shall may must not no nor if when while than under over out off between before after
    during without within upon per any all both each other such same
    """.split()
)


@dataclass(frozen=True)
class Coreference:
    """One decided identity, kept so a run can explain itself."""

    canonical: str
    members: tuple[str, ...]
    agreeing_docs: int
    anchors: tuple[str, ...]

    @property
    def folded(self) -> tuple[str, ...]:
        return tuple(name for name in self.members if name != self.canonical)

    def __str__(self) -> str:
        return (
            f"{', '.join(self.folded)} -> {self.canonical} "
            f"(same value in {self.agreeing_docs} document(s); "
            f"shared wording: {', '.join(self.anchors)})"
        )


def merge_coreferent(induction: Induction) -> list[Coreference]:
    """Fold the candidates the documents prove are one value, in place.

    Returns what was merged. `induction.aliases` is filled so the template builder
    can still resolve a placeholder whose own candidate no longer exists.
    """
    candidates = dict(induction.variables)
    vocabulary = anchor_vocabulary(induction.clusters)
    merges = _resolve(candidates, vocabulary)

    for merge in merges:
        induction.variables[merge.canonical] = _fold(merge, candidates)
        for name in merge.folded:
            del induction.variables[name]
            induction.aliases[name] = merge.canonical

    return merges


def anchor_vocabulary(clusters: list[SectionCluster]) -> frozenset[str]:
    """Words specific enough that sharing one means something.

    Learned from the corpus: a word most of the shared lines carry cannot tell two
    of those lines apart, so it is not allowed to license a merge.
    """
    lines = [group.masked for cluster in clusters for group in cluster.groups]
    if not lines:
        return frozenset()

    counts: dict[str, int] = {}
    for line in lines:
        for word in words(line):
            counts[word] = counts.get(word, 0) + 1

    ceiling = MAX_ANCHOR_LINE_SHARE * len(lines)
    return frozenset(word for word, count in counts.items() if count <= ceiling)


def words(text: str) -> set[str]:
    """Informative words of a line: no placeholders, no markers, no function words."""
    stripped = MARKER.sub(" ", PLACEHOLDER.sub(" ", text))
    return {
        word
        for word in WORD.findall(stripped.lower())
        if len(word) >= MIN_ANCHOR_LENGTH and word not in STOPWORDS
    }


def normalise(value: str) -> str:
    """Compare values as written, ignoring spacing and trailing punctuation."""
    return re.sub(r"\s+", " ", value).strip().strip(".,;:").casefold()


def anchors_between(
    left: VariableCandidate, right: VariableCandidate, vocabulary: frozenset[str]
) -> tuple[str, ...] | None:
    """The shared anchors licensing a merge, or None when the evidence is short.

    All four conditions from the module docstring are checked here, so there is one
    place to read what "the same value" means.
    """
    if left.type_hint != right.type_hint:
        return None

    ours, theirs = _values(left), _values(right)
    shared = set(ours) & set(theirs)
    if len(shared) < MIN_COREFERENCE_DOCS:
        return None
    if any(ours[doc_id] != theirs[doc_id] for doc_id in shared):
        return None

    ours_words = _context_words(left) & vocabulary
    theirs_words = _context_words(right) & vocabulary
    return tuple(sorted(ours_words & theirs_words)) or None


def _values(candidate: VariableCandidate) -> dict[str, str]:
    return {example.doc_id: normalise(example.value) for example in candidate.examples}


def _context_words(candidate: VariableCandidate) -> set[str]:
    return {word for context in candidate.contexts for word in words(context)}


def _resolve(
    candidates: dict[str, VariableCandidate], vocabulary: frozenset[str]
) -> list[Coreference]:
    """Group the qualifying pairs into classes, in an order that does not depend on dict order."""
    names = sorted(candidates)
    parent = {name: name for name in names}
    anchors: dict[str, set[str]] = {}

    def find(name: str) -> str:
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            shared = anchors_between(candidates[left], candidates[right], vocabulary)
            if shared is None:
                continue
            root = find(left)
            parent[find(right)] = root
            anchors.setdefault(root, set()).update(shared)

    classes: dict[str, list[str]] = {}
    for name in names:
        classes.setdefault(find(name), []).append(name)

    merges = []
    for root, members in sorted(classes.items()):
        if len(members) < 2:
            continue
        canonical = _canonical(members, candidates)
        docs = {
            example.doc_id for name in members for example in candidates[name].examples
        }
        merges.append(
            Coreference(
                canonical=canonical,
                members=tuple(sorted(members)),
                agreeing_docs=len(docs),
                # Union rather than intersection: in a class of three, A and C can be
                # one value through B without sharing a word directly.
                anchors=tuple(sorted(anchors.get(root, set()))),
            )
        )
    return merges


def _canonical(members: list[str], candidates: dict[str, VariableCandidate]) -> str:
    """The member with the widest evidence, so the kept context is the best attested."""
    return min(members, key=lambda name: (-len(candidates[name].examples), name))


def _fold(merge: Coreference, candidates: dict[str, VariableCandidate]) -> VariableCandidate:
    """One candidate carrying every sentence and every observed value of the class."""
    base = candidates[merge.canonical]
    contexts = list(base.contexts)
    examples = list(base.examples)
    seen = {example.doc_id for example in examples}

    for name in merge.folded:
        other = candidates[name]
        contexts.extend(context for context in other.contexts if context not in contexts)
        for example in other.examples:
            if example.doc_id not in seen:
                examples.append(example)
                seen.add(example.doc_id)

    return VariableCandidate(
        induced_name=merge.canonical,
        type_hint=base.type_hint,
        context=base.context,
        examples=examples,
        contexts=contexts,
        merged_from=list(merge.folded),
    )
