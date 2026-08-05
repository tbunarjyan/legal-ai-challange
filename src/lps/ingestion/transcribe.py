"""A PDF to the markdown the rest of the system learns from.

One vision call per page, then the pages are stitched. The alternative - reading
the PDF's own text layer and inferring structure from font sizes and coordinates -
was tried first and abandoned: a text layer gives you positioned fragments, and
turning those back into "this is a heading, this is a key/value field, these three
printed lines are one sentence" is a stack of heuristics tuned to one firm's
letterhead. It also cannot read a scan at all, and a lawyer's archive has scans in
it. A vision model reads the page the way the lawyer does.

The text layer is still used, for one thing: it is the fallback when the active
backend has no vision or a page comes back unreadable. That result is marked
degraded rather than passed off as a clean transcription.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from lps.config import Config
from lps.observability import ingest_log
from lps.provider import Cache, Provider
from lps.provider.contract import call_text
from lps.provider.errors import ContractError
from lps.provider.types import Budget, Recorder
from lps.ingestion.render import Page, UnreadablePDF, render_pages
from lps.settings import setting

ROLE = "transcriber"
BLANK = "[blank page]"
# What the prompt is told to emit where it could not read, and what therefore has
# to survive into the markdown for a human to find.
UNREADABLE = re.compile(r"\[(?:illegible|unreadable[^\]]*)\]")
# The marker the prompt asks for when a page opens mid-sentence. Asked for rather
# than inferred: only the model can see that the page begins in the middle of
# something, and guessing it from the text goes wrong on exactly the case that
# matters - "...as a Senior Software" / "Developer from June 1, 2019" reads like a
# new sentence and is not one.
CONTINUATION = re.compile(r"^\[continues\]\s*", re.IGNORECASE)
# The conservative fallback for a page where the model forgot the marker: the
# previous page ends unfinished and this one opens on something that cannot start
# a sentence at all.
OPENS_MID_SENTENCE = re.compile(r"^[a-z0-9,;)\u2013-]")

# Running-furniture detection. A footer is short and on most pages; legal prose is
# neither, which is what keeps this from eating the document.
MIN_PAGES_FOR_FURNITURE = 3
FURNITURE_PAGE_SHARE = 0.5
MAX_FURNITURE_LENGTH = 90
PAGE_MARKER = re.compile(
    # Either a page word and a number - "Seite 3", "Page 2 of 7" - or a number
    # alone on its own line. Not a numbered heading: "## 4" is a section in a
    # German filing, and "s. 1" is a statute reference, so neither is touched.
    r"^(?:(?:#{1,6}\s*)?(?:seite|page)\s*\d+(?:\s*(?:/|of|von)\s*\d+)?|\d+)\s*$",
    re.IGNORECASE,
)


@dataclass
class PageResult:
    """One page's transcript, and how it was obtained."""

    number: int
    markdown: str
    source: str  # "vision" | "text_layer"
    warning: str = ""

    @property
    def blank(self) -> bool:
        return self.markdown.strip() in ("", BLANK)


@dataclass
class Ingested:
    """One PDF, transcribed."""

    path: Path
    markdown: str
    pages: list[PageResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def degraded(self) -> bool:
        """Whether any page did not come back from a vision model cleanly.

        Surfaced rather than hidden: a degraded transcription still learns, but a
        lawyer should know the difference before a template is built from it.
        """
        return any(page.source != "vision" for page in self.pages) or bool(self.warnings)

    @property
    def unreadable_regions(self) -> int:
        return len(UNREADABLE.findall(self.markdown))


def ingest_pdf(
    path: Path,
    provider: Provider,
    *,
    config: Config,
    dpi: int | None = None,
    budget: Budget | None = None,
    cache: Cache | None = None,
    recorder: Recorder | None = None,
    run_id: str = "ingest",
) -> Ingested:
    """Transcribe `path` into markdown.

    Pages are transcribed concurrently and independently: a page is a page, and
    one that fails should not cost the other thirty-nine. Ordering is restored
    from the page number afterwards.
    """
    pages = render_pages(path, dpi=dpi)
    vision = _has_vision(provider)
    if not vision:
        ingest_log.warning(
            "%s cannot see images, so %s is being read from its text layer instead",
            getattr(provider, "name", "provider"), path.name,
        )

    workers = min(int(setting("ingestion.max_workers")), len(pages))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(
            pool.map(
                lambda page: _transcribe_page(
                    page, provider, config=config, vision=vision,
                    budget=budget, cache=cache, recorder=recorder, run_id=run_id,
                ),
                pages,
            )
        )

    results.sort(key=lambda result: result.number)
    warnings = [f"page {result.number}: {result.warning}" for result in results if result.warning]
    ingested = Ingested(path=path, markdown=stitch(results), pages=results, warnings=warnings)
    ingest_log.info(
        "%s transcribed: %d pages, %d chars, %d from vision, %d unreadable regions",
        path.name, len(results), len(ingested.markdown),
        sum(1 for result in results if result.source == "vision"), ingested.unreadable_regions,
    )
    return ingested


def _transcribe_page(
    page: Page,
    provider: Provider,
    *,
    config: Config,
    vision: bool,
    budget: Budget | None,
    cache: Cache | None,
    recorder: Recorder | None,
    run_id: str,
) -> PageResult:
    if not vision:
        return PageResult(
            number=page.number,
            markdown=from_text_layer(page),
            source="text_layer",
            warning="" if page.text_layer else "no text layer and no vision, nothing to read",
        )

    payload = {"page_number": page.number, "pixels": f"{page.image.width}x{page.image.height}"}
    try:
        markdown = call_text(
            provider, ROLE, payload,
            config=config, image=page.image, budget=budget,
            cache=cache, recorder=recorder, run_id=run_id,
        )
    except ContractError as error:
        # A page the model would not read is not a reason to lose the document.
        # The text layer is worse and honest; a scan has none and the page is
        # reported as lost.
        if not bool(setting("ingestion.fallback_to_text_layer")):
            raise
        ingest_log.error("page %d failed on the model, falling back: %s", page.number, error)
        return PageResult(
            number=page.number,
            markdown=from_text_layer(page),
            source="text_layer",
            warning=f"vision failed ({error}), read from the text layer",
        )

    result = PageResult(number=page.number, markdown=strip_fence(markdown), source="vision")
    minimum = int(setting("ingestion.min_page_characters"))
    if not result.blank and len(result.markdown.strip()) < minimum:
        result.warning = f"only {len(result.markdown.strip())} characters transcribed, worth a look"
    return result


def _has_vision(provider: Provider) -> bool:
    asks = getattr(provider, "sees_images", None)
    return bool(asks()) if callable(asks) else False


def from_text_layer(page: Page) -> str:
    """The page's embedded text, as-is.

    Deliberately not dressed up as structured markdown. Inferring headings from a
    text layer is the guessing this module exists to avoid, and a fallback that
    invented structure would be indistinguishable from a real transcription in
    everything downstream.
    """
    return page.text_layer


def strip_fence(text: str) -> str:
    """Remove a ```markdown fence the model wrapped its whole answer in."""
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def stitch(results: list[PageResult]) -> str:
    """Join page transcripts into one document.

    Two things happen here, and both are things a page-at-a-time reader cannot do.
    A sentence split across a page break is put back together, because everything
    downstream compares sentences across documents to find what the firm always
    says, and a fragment matches nothing. And the running furniture is dropped -
    the letterhead, the form's revision stamp, the page number - which is only
    identifiable as furniture once you can see that it is on every page.
    """
    pages = [result for result in results if not result.blank]
    bodies = drop_running_furniture([result.markdown.strip() for result in pages])

    document = ""
    for body in bodies:
        marked = bool(CONTINUATION.match(body))
        body = CONTINUATION.sub("", body, count=1).strip()
        if not body:
            continue
        if not document:
            document = body
            continue
        if marked or _joins(document, body):
            document = _join(document, body)
            continue
        document = f"{document}\n\n{body}"
    return document.strip() + "\n"


def drop_running_furniture(pages: list[str]) -> list[str]:
    """Remove the lines that repeat across pages because they are page furniture.

    The prompt asks the model to leave headers and footers out, and per page it
    cannot reliably tell: a court's name at the top of page 3 looks exactly like a
    heading. Repetition is the signal, and it only exists across the whole
    document, so it is applied here instead - deterministically, where it can be
    read in a diff rather than argued with in a prompt.

    Deliberately conservative. A line has to be short, and present on at least half
    the pages of a document that has enough pages for that to mean something.
    Substantive legal prose is neither.
    """
    if len(pages) < MIN_PAGES_FOR_FURNITURE:
        return [_without_page_markers(page) for page in pages]

    counts: dict[str, int] = {}
    for page in pages:
        for line in {_furniture_key(line) for line in page.splitlines() if _could_be_furniture(line)}:
            counts[line] = counts.get(line, 0) + 1

    threshold = max(2, round(len(pages) * FURNITURE_PAGE_SHARE))
    furniture = {line for line, count in counts.items() if count >= threshold}
    if furniture:
        ingest_log.info("dropping %d line(s) of running page furniture", len(furniture))

    kept: list[str] = []
    for page in pages:
        lines = [
            line for line in page.splitlines()
            if not (_could_be_furniture(line) and _furniture_key(line) in furniture)
        ]
        kept.append(_without_page_markers("\n".join(lines)).strip())
    return kept


def _could_be_furniture(line: str) -> bool:
    """Whether a line is short enough that repeating it means it is not content."""
    stripped = line.strip()
    return bool(stripped) and len(stripped) <= MAX_FURNITURE_LENGTH


def _furniture_key(line: str) -> str:
    """A comparison key that survives markdown and a transcription wobble.

    Case, punctuation and the model's own heading marks are dropped, because the
    same footer comes back as `## Foo` on one page and `Foo` on the next.
    """
    return re.sub(r"[^a-z0-9]+", " ", line.strip().lower()).strip()


def _without_page_markers(text: str) -> str:
    """Remove page-number lines, which repeat in form but never in content."""
    return "\n".join(line for line in text.splitlines() if not PAGE_MARKER.match(line.strip()))


def _join(document: str, page: str) -> str:
    """Splice `page`'s opening paragraph onto `document`'s closing one."""
    head, _, tail = document.rpartition("\n\n")
    first, _, rest = page.partition("\n\n")
    joined = f"{tail.rstrip()} {first.lstrip()}"
    return "\n\n".join(part for part in (head, joined, rest) if part.strip())


def _joins(document: str, page: str) -> bool:
    """Whether `page` clearly continues `document`, with no marker to say so.

    Deliberately narrow. The marker in the prompt is the real mechanism; this only
    catches the unambiguous case where the page opens on something that cannot
    begin a sentence, and leaves every judgement call as a paragraph break, since
    a missed join costs an alignment and a wrong one corrupts the text.
    """
    tail = document.rstrip().splitlines()[-1].strip() if document.strip() else ""
    head = page.lstrip().splitlines()[0].strip() if page.strip() else ""
    if not tail or not head:
        return False
    # A heading, a list item or a table row on either side means the break is real.
    if tail.startswith(("#", "-", "*", "|")) or head.startswith(("#", "-", "*", "|")):
        return False
    if tail.endswith((".", ":", "!", "?", '"')) or re.match(r"^\d+\.", head):
        return False
    return bool(OPENS_MID_SENTENCE.match(head))


__all__ = ["Ingested", "PageResult", "UnreadablePDF", "ingest_pdf", "stitch"]
