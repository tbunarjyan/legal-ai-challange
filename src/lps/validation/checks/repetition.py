"""Checks that no drafted passage says what the document already said.

A section is usually several gaps separated by shared lines, and a model that
answers the whole section rather than its own gap produces a document stating the
same facts three or four times over. The drafter prompt forbids it, which is not
the same as it not happening: repetition is a property of the rendered text, so it
is decided here rather than left to the critic's judgement.

Comparison is by sentence, because a passage is as often repeated in a different
shape as verbatim - three bullets restated as one paragraph is the common case,
and nothing about that is visible line by line.

Only drafted sentences are ever blamed. Template-owned lines are the firm's own
language, and text the lawyer pinned is theirs to repeat as they see fit.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from lps.settings import setting
from lps.validation.registry import CheckContext, register

MIN_WORDS: int = int(setting("validation.repetition.min_words"))
SIMILARITY: float = float(setting("validation.repetition.similarity"))

PINNED_PREFIX = "block:"
MAX_REPORTED = 3

MARKUP = re.compile(r"[*_`~#]+")
LIST_MARKER = re.compile(r"^\s*(?:[-*+\u2022]|\(?\d+[.)]|\(?[a-z][.)])\s+", re.IGNORECASE)
SENTENCE_END = re.compile(r"(?<=[.!?:;])\s+")
PUNCTUATION = re.compile(r"[^\w\s€]+")


def sentences(line: str) -> list[str]:
    """The sentences of one rendered line, reduced to their words.

    Bullets, numbering, bold and punctuation all go: a model restating a passage
    rarely restates its markup, so `1. **Employment**: the plaintiff was...` and
    `- The Plaintiff was...` have to compare as the same sentence.
    """
    stripped = MARKUP.sub("", LIST_MARKER.sub("", line))
    parts = (" ".join(PUNCTUATION.sub(" ", part.lower()).split()) for part in SENTENCE_END.split(stripped))
    return [part for part in parts if len(part.split()) >= MIN_WORDS]


@register("no_repeated_content")
def no_repeated_content(ctx: CheckContext, params: dict) -> tuple[bool, str, list[str]]:
    lines = ctx.rendered.text.splitlines()
    drafted: list[tuple[int, str, str]] = []  # line number, element_id, sentence
    template_owned: list[tuple[str, str]] = []  # element_id, sentence

    for entry in ctx.rendered.provenance:
        pinned = bool(ctx.facts.get(f"{PINNED_PREFIX}{entry.element_id}").strip())
        drafted_here = entry.kind == "generated" and not pinned
        for number in range(entry.start_line, entry.end_line + 1):
            if not 0 < number <= len(lines):
                continue
            for sentence in sentences(lines[number - 1]):
                if drafted_here:
                    drafted.append((number, entry.element_id, sentence))
                else:
                    template_owned.append((entry.element_id, sentence))

    repeats: list[str] = []
    culprits: list[str] = []
    # Template lines count wherever they sit, since repeating the line that follows
    # a gap is as wrong as repeating the one before it. Drafted sentences only count
    # once they have been reached, so the first statement of a fact is the one kept.
    seen: list[tuple[str, str]] = list(template_owned)

    for _, element_id, sentence in sorted(drafted):
        match = _closest(sentence, seen)
        if match:
            source, ratio = match
            where = "repeats itself" if source == element_id else f"restates {source}"
            repeats.append(f'{element_id} {where} ({ratio:.0%}): "{_clip(sentence)}"')
            if element_id not in culprits:
                culprits.append(element_id)
        seen.append((element_id, sentence))

    if repeats:
        shown = "; ".join(repeats[:MAX_REPORTED])
        more = f" and {len(repeats) - MAX_REPORTED} more" if len(repeats) > MAX_REPORTED else ""
        return False, f"Repeated content: {shown}{more}.", culprits

    return True, f"No drafted sentence repeats another ({len(drafted)} compared).", []


def _closest(sentence: str, seen: list[tuple[str, str]]) -> tuple[str, float] | None:
    """The most similar sentence already in the document, if it counts as a repeat.

    difflib's cheap upper bounds are tried first so the expensive comparison only
    runs on pairs that could plausibly clear the threshold. autojunk is off: it
    treats any character occurring in more than 1% of a long sequence as noise,
    which for prose means most of the alphabet.
    """
    best: tuple[str, float] | None = None
    for element_id, candidate in seen:
        matcher = SequenceMatcher(None, sentence, candidate, autojunk=False)
        if matcher.real_quick_ratio() < SIMILARITY or matcher.quick_ratio() < SIMILARITY:
            continue
        ratio = matcher.ratio()
        if ratio >= SIMILARITY and (best is None or ratio > best[1]):
            best = (element_id, ratio)
    return best


def _clip(text: str, width: int = 60) -> str:
    return text if len(text) <= width else text[:width].rstrip() + "..."
