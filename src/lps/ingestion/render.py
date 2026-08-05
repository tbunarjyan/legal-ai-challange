"""PDF pages to images, as cheaply as a vision model can still read them.

DPI is the only cost dial that matters here, and both vendors put a ceiling on
what a higher one buys: OpenAI scales the short side to 768px before tiling, so
for A4 anything above ~93 DPI is thrown away before the model sees it, and
Anthropic bills by pixel area, so a high DPI is charged in full. The default in
config.yaml sits just above OpenAI's cut-off; `ingestion.dpi` moves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from lps.observability import ingest_log
from lps.provider.types import PageImage
from lps.settings import setting


class UnreadablePDF(Exception):
    """The file is not a PDF this system can open, or has no pages."""


@dataclass(frozen=True)
class Page:
    """One page, rendered for a vision model and with its text layer alongside.

    Both are carried because they answer to different failures: the image is what
    the model reads, and `text_layer` is the fallback for a backend that cannot
    see images at all. It is empty for a scan.
    """

    image: PageImage
    text_layer: str

    @property
    def number(self) -> int:
        return self.image.page_number


def open_pdf(path: Path):
    """The PyMuPDF document for `path`, with a readable error when it is not one.

    PyMuPDF is imported here rather than at module scope so that the rest of the
    system - and the whole test suite that never touches a PDF - does not need it
    installed.
    """
    try:
        import pymupdf
    except ImportError as error:  # pragma: no cover - exercised by install state
        raise UnreadablePDF(
            "Reading PDFs needs the 'pymupdf' package. Reinstall with: make setup"
        ) from error

    try:
        document = pymupdf.open(path)
    except Exception as error:
        raise UnreadablePDF(f"{path.name} could not be opened as a PDF: {error}") from error
    if document.page_count == 0:
        document.close()
        raise UnreadablePDF(f"{path.name} has no pages.")
    return document


def render_pages(path: Path, *, dpi: int | None = None) -> list[Page]:
    """Every page of `path`, rendered once.

    Held in memory rather than written to disk: a 40-page document at the default
    DPI is about 3MB, and keeping the bytes off disk means an uploaded filing
    leaves nothing behind but what the caller chooses to save.
    """
    import pymupdf

    resolution = dpi if dpi is not None else int(setting("ingestion.dpi"))
    greyscale = bool(setting("ingestion.greyscale"))
    long_edge = int(setting("ingestion.max_pixels_long_edge"))
    max_pages = int(setting("ingestion.max_pages"))

    document = open_pdf(path)
    try:
        if document.page_count > max_pages:
            raise UnreadablePDF(
                f"{path.name} is {document.page_count} pages, over the {max_pages}-page limit "
                f"in ingestion.max_pages. Split it, or raise the limit knowingly - "
                f"every page is a model call."
            )

        pages: list[Page] = []
        for index, page in enumerate(document, start=1):
            effective = _fit(page.rect.width, page.rect.height, resolution, long_edge)
            pixmap = page.get_pixmap(
                dpi=effective,
                colorspace=pymupdf.csGRAY if greyscale else pymupdf.csRGB,
            )
            pages.append(
                Page(
                    image=PageImage(
                        png=pixmap.tobytes("png"),
                        width=pixmap.width,
                        height=pixmap.height,
                        page_number=index,
                    ),
                    text_layer=page.get_text("text").strip(),
                )
            )

        total_kb = sum(page.image.kilobytes for page in pages)
        first = pages[0].image
        ingest_log.info(
            "%s %d pages at %d dpi, %dx%d, %dKB total",
            path.name, len(pages), resolution, first.width, first.height, total_kb,
        )
        return pages
    finally:
        document.close()


def _fit(width_pt: float, height_pt: float, dpi: int, long_edge: int) -> int:
    """`dpi`, lowered if it would push an unusually large page over the ceiling.

    Page geometry is in points, so pixels are points * dpi / 72. A4 at the default
    stays untouched; an A3 exhibit comes down instead of becoming an expensive
    image nobody asked for.
    """
    longest_pt = max(width_pt, height_pt)
    if longest_pt <= 0:
        return dpi
    capped = int(long_edge * 72 / longest_pt)
    return max(1, min(dpi, capped))
