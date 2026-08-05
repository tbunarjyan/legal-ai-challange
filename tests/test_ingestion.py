"""PDF ingestion: rendering, stitching, cost control and the vendor payloads.

The vision call itself is not tested against a live model - that costs money and
is not deterministic. What is tested is everything around it that can be wrong
silently: the DPI actually used, the cache key that keeps page 3 from being served
page 1's transcript, the shape of each vendor's request, and the fallback when a
backend cannot see.

The PDFs are generated here rather than committed, so the suite has a document
with a known page count and known text without carrying a binary in git.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")

from lps.config import Config
from lps.ingestion import UnreadablePDF, ingest_pdf, render_pages, stitch
from lps.ingestion.transcribe import PageResult, strip_fence
from lps.provider import FakeProvider, cache_key
from lps.provider.types import PageImage


def make_pdf(path: Path, pages: list[str], width: float = 595, height: float = 842) -> Path:
    document = pymupdf.open()
    for body in pages:
        page = document.new_page(width=width, height=height)
        page.insert_text((72, 100), body, fontsize=11)
    document.save(path)
    document.close()
    return path


@pytest.fixture
def two_pager(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "filing.pdf", ["DISMISSAL PROTECTION SUIT", "STATEMENT OF CLAIM"])


def page_image(payload: bytes = b"page-one-bytes") -> PageImage:
    return PageImage(png=payload, width=794, height=1123, page_number=1)


# --- rendering -----------------------------------------------------------


def test_a4_renders_at_the_configured_dpi(two_pager: Path) -> None:
    """96 DPI on A4 is 794x1123. The number matters: it is just above the point
    where OpenAI stops looking, so a change here changes what a page costs."""
    pages = render_pages(two_pager)

    assert [page.number for page in pages] == [1, 2]
    assert (pages[0].image.width, pages[0].image.height) == (794, 1123)


def test_a_lower_dpi_costs_fewer_pixels(two_pager: Path) -> None:
    small = render_pages(two_pager, dpi=72)[0].image
    large = render_pages(two_pager, dpi=150)[0].image

    assert small.width < large.width
    assert len(small.png) < len(large.png)


def test_an_oversized_page_is_capped_rather_than_rendered_in_full(tmp_path: Path) -> None:
    """An A3 exhibit at full DPI would be an expensive image nobody asked for."""
    a3 = make_pdf(tmp_path / "exhibit.pdf", ["EXHIBIT"], width=1191, height=1684)

    image = render_pages(a3, dpi=300)[0].image

    assert max(image.width, image.height) <= 1400


def test_a_document_over_the_page_limit_is_refused(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("lps.ingestion.render.setting", _settings_with(max_pages=2))
    long_document = make_pdf(tmp_path / "long.pdf", ["one", "two", "three"])

    with pytest.raises(UnreadablePDF, match="over the 2-page limit"):
        render_pages(long_document)


def test_a_file_that_is_not_a_pdf_says_so(tmp_path: Path) -> None:
    not_a_pdf = tmp_path / "notes.pdf"
    not_a_pdf.write_text("this is not a PDF")

    with pytest.raises(UnreadablePDF, match="could not be opened"):
        render_pages(not_a_pdf)


def test_the_text_layer_comes_back_alongside_the_image(two_pager: Path) -> None:
    pages = render_pages(two_pager)

    assert "DISMISSAL PROTECTION SUIT" in pages[0].text_layer


# --- the cache key -------------------------------------------------------


def test_two_pages_do_not_share_a_cache_entry() -> None:
    """The transcriber prompt is identical for every page of a document, so a key
    over the prompt alone would serve page 1's transcript for the whole file."""
    first = cache_key("openai", "transcriber", "m", "prompt", page_image(b"page-1"))
    second = cache_key("openai", "transcriber", "m", "prompt", page_image(b"page-2"))

    assert first != second


def test_the_same_page_does_share_one() -> None:
    repeat = cache_key("openai", "transcriber", "m", "prompt", page_image())

    assert repeat == cache_key("openai", "transcriber", "m", "prompt", page_image())


# --- the fallback --------------------------------------------------------


def test_a_backend_without_vision_reads_the_text_layer(two_pager: Path, config: Config) -> None:
    result = ingest_pdf(two_pager, FakeProvider(), config=config)

    assert [page.source for page in result.pages] == ["text_layer", "text_layer"]
    assert "DISMISSAL PROTECTION SUIT" in result.markdown


def test_a_text_layer_transcription_is_reported_as_degraded(two_pager: Path, config: Config) -> None:
    """A lawyer should not be told a scan was read when its text layer was."""
    result = ingest_pdf(two_pager, FakeProvider(), config=config)

    assert result.degraded


def test_a_page_the_model_refuses_falls_back_instead_of_losing_the_document(
    two_pager: Path, config: Config, monkeypatch
) -> None:
    from lps.provider.errors import ContractError

    def refuse(*args, **kwargs):
        raise ContractError("model said no")

    monkeypatch.setattr("lps.ingestion.transcribe.call_text", refuse)
    monkeypatch.setattr("lps.ingestion.transcribe._has_vision", lambda provider: True)

    result = ingest_pdf(two_pager, FakeProvider(), config=config)

    assert all(page.source == "text_layer" for page in result.pages)
    assert any("vision failed" in warning for warning in result.warnings)


def test_pages_come_back_in_order_however_they_were_transcribed(
    two_pager: Path, config: Config, monkeypatch
) -> None:
    """Pages are transcribed concurrently, so ordering cannot be left to chance."""
    monkeypatch.setattr("lps.ingestion.transcribe._has_vision", lambda provider: True)
    monkeypatch.setattr(
        "lps.ingestion.transcribe.call_text",
        lambda provider, role, payload, **kwargs: f"## SECTION {payload['page_number']}",
    )

    result = ingest_pdf(two_pager, FakeProvider(), config=config)

    assert result.markdown.splitlines()[0] == "## SECTION 1"
    assert [page.number for page in result.pages] == [1, 2]


# --- stitching -----------------------------------------------------------


def drafted(*pages: str) -> str:
    return stitch([PageResult(number=index, markdown=text, source="vision")
                   for index, text in enumerate(pages, start=1)])


def test_a_sentence_split_by_a_page_break_is_put_back_together() -> None:
    """The point of the join: alignment across documents has to compare whole
    sentences, not the fragments a page break left behind.

    The marker is what makes this reliable. "Developer from June 1, 2019" reads
    like the start of a new sentence, and no amount of inspecting the text will
    tell you otherwise - only the model that saw the page can say."""
    joined = drafted(
        "The Plaintiff was employed by the Defendant as a Senior Software",
        "[continues] Developer from June 1, 2019 until the contested dismissal.",
    )

    assert "Senior Software Developer from June 1, 2019" in joined


def test_a_page_continuing_lowercase_is_joined_without_a_marker() -> None:
    """The fallback, for a page where the model forgot to mark the continuation."""
    joined = drafted("The dismissal was stated to be for operational", "reasons due to restructuring.")

    assert "for operational reasons due to restructuring." in joined


def test_the_marker_never_appears_in_the_output() -> None:
    joined = drafted("An unfinished clause", "[continues] that ends here.")

    assert "[continues]" not in joined


def test_a_marked_page_is_joined_even_when_the_previous_looked_finished() -> None:
    """The model's own report beats what the punctuation suggests: a page can end
    on an abbreviation's full stop and still be mid-sentence."""
    joined = drafted("payable under s. 1a KSchG et seq.", "[continues] within two weeks of service.")

    assert "et seq. within two weeks" in joined


def test_a_page_starting_on_a_heading_is_not_joined() -> None:
    joined = drafted("some trailing prose", "## STATEMENT OF CLAIM")

    assert "## STATEMENT OF CLAIM" in joined.splitlines()


def test_a_page_starting_a_new_numbered_item_is_not_joined() -> None:
    joined = drafted("1. The first item", "2. The second item")

    assert "2. The second item" in joined.splitlines()


def test_a_completed_sentence_is_not_joined_to_the_next_page() -> None:
    joined = drafted("The claim is well founded.", "The remedy is set out below.")

    assert "founded. The remedy" not in joined


def test_a_blank_page_leaves_no_gap() -> None:
    joined = drafted("## ONE", "[blank page]", "## TWO")

    assert "[blank page]" not in joined
    assert joined.splitlines() == ["## ONE", "", "## TWO"]


# --- running furniture ---------------------------------------------------


def test_a_footer_on_every_page_is_dropped() -> None:
    """The model cannot see that a line repeats - it only ever sees one page - so
    this is the stitcher's job, and it is the real footer of a real form."""
    joined = drafted(
        "## An das\n\nArbeitsgericht Dresden – ordentliche Kündigung\n\nStand: Juli 2022",
        "1. Es wird festgestellt.\n\nArbeitsgericht Dresden – ordentliche Kündigung\n\nStand: Juli 2022",
        "## Anlagen\n\nArbeitsgericht Dresden – ordentliche Kündigung\n\nStand: Juli 2022",
    )

    assert "Stand: Juli 2022" not in joined
    assert "ordentliche Kündigung" not in joined
    assert "1. Es wird festgestellt." in joined


def test_a_footer_that_comes_back_as_a_heading_on_one_page_is_still_dropped() -> None:
    """Repeated furniture is often marked up inconsistently: a letterhead reads as
    a heading on the page where nothing precedes it."""
    joined = drafted(
        "## Labor Court Munich\n\nreal content one",
        "Labor Court Munich\n\nreal content two",
        "**Labor Court Munich**\n\nreal content three",
    )

    assert "Labor Court Munich" not in joined
    assert joined.count("real content") == 3


def test_page_numbers_are_dropped_however_they_are_written() -> None:
    joined = drafted("content one\n\nSeite 3", "content two\n\nPage 2 of 7", "content three\n\n4")

    assert "Seite 3" not in joined
    assert "Page 2 of 7" not in joined
    assert joined.count("content") == 3


def test_a_numbered_section_heading_is_not_mistaken_for_a_page_number() -> None:
    """German filings number their sections, so "## 4" is content. Dropping it
    would take the section's heading and leave its body orphaned."""
    joined = drafted("## 1\n\nfirst section", "## 2\n\nsecond section", "## 3\n\nthird section")

    assert "## 1" in joined
    assert "## 3" in joined


def test_substantive_prose_repeated_across_pages_is_kept() -> None:
    """The guard that keeps this from eating the document: a real clause is long,
    and length is what separates it from a footer."""
    clause = (
        "The dismissal is socially unjustified and therefore legally ineffective "
        "pursuant to section 1 paragraph 1 of the Dismissal Protection Act."
    )
    joined = drafted(f"## ONE\n\n{clause}", f"## TWO\n\n{clause}", f"## THREE\n\n{clause}")

    assert joined.count(clause) == 3


def test_a_two_page_document_keeps_a_line_that_appears_on_both() -> None:
    """On two pages, "appears on every page" is one repeat, which is not evidence."""
    joined = drafted("## JUDGMENT\n\nSigned by the Judge", "## REASONS\n\nSigned by the Judge")

    assert joined.count("Signed by the Judge") == 2


def test_an_unreadable_region_survives_into_the_markdown(config: Config, two_pager: Path, monkeypatch) -> None:
    """A model that cannot read a figure must not be able to hide that it could
    not: the whole point of flagging it is that a human sees it."""
    monkeypatch.setattr("lps.ingestion.transcribe._has_vision", lambda provider: True)
    monkeypatch.setattr(
        "lps.ingestion.transcribe.call_text",
        lambda *args, **kwargs: "Salary was EUR [illegible] per month.",
    )

    result = ingest_pdf(two_pager, FakeProvider(), config=config)

    assert result.unreadable_regions == 2
    assert result.degraded is False or bool(result.warnings)


def test_a_whole_answer_wrapped_in_a_fence_is_unwrapped() -> None:
    assert strip_fence("```markdown\n# TITLE\n```") == "# TITLE"
    assert strip_fence("# TITLE") == "# TITLE"
    # A fence around one code block inside a longer answer is content, not wrapping.
    assert strip_fence("# TITLE\n\n```\nkeep me\n```").startswith("# TITLE")


# --- the vendor payloads -------------------------------------------------


def test_openai_sends_the_page_as_an_image_part_at_high_detail() -> None:
    from lps.provider.openai import _input

    content = _input("read this", page_image())[0]["content"]

    assert content[0]["type"] == "input_text"
    assert content[1]["image_url"].startswith("data:image/png;base64,")
    # Without high detail the model describes the layout instead of reading it.
    assert content[1]["detail"] == "high"


def test_openai_sends_a_bare_string_when_there_is_no_image() -> None:
    from lps.provider.openai import _input

    assert _input("just text", None) == "just text"


def test_anthropic_sends_the_image_before_the_instructions() -> None:
    from lps.provider.anthropic import _content

    content = _content("read this", page_image())

    assert content[0]["type"] == "image"
    assert content[0]["source"]["media_type"] == "image/png"
    assert content[1]["text"] == "read this"


def test_anthropic_sends_a_bare_string_when_there_is_no_image() -> None:
    from lps.provider.anthropic import _content

    assert _content("just text", None) == "just text"


def test_a_text_only_adapter_refuses_an_image_rather_than_transcribing_nothing() -> None:
    """Dropping the image silently would produce a confident transcript of a blank
    page, which is the worst available outcome."""
    from lps.provider.errors import ProviderStartupError
    from lps.provider.remote import RemoteProvider

    class TextOnly(RemoteProvider):
        name = "text-only"

        def __init__(self) -> None:  # no key, no SDK: the base class is not needed here
            pass

    with pytest.raises(ProviderStartupError, match="cannot send page images"):
        TextOnly().complete("transcriber", "prompt", {}, "model", page_image())


def test_the_offline_stand_in_admits_it_cannot_see() -> None:
    assert FakeProvider().sees_images() is False


def _settings_with(**overrides):
    """A `setting` stand-in that overrides some ingestion keys and defers the rest."""
    from lps.settings import setting as real

    def fake(key: str):
        name = key.rsplit(".", 1)[-1]
        return overrides[name] if name in overrides else real(key)

    return fake
