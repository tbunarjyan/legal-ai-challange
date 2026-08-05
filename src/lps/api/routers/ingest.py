"""PDF upload to markdown, and the sample corpus for comparison.

Transcription is synchronous rather than a job: pages are read concurrently, so
even a long filing is seconds rather than minutes, and the lawyer has to read the
markdown before learning from it anyway.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from lps.api.deps import context
from lps.api.models import (
    IngestedDocument,
    IngestResult,
    PageTranscript,
    ParsedSummary,
)
from lps.ingestion import UnreadablePDF, ingest_pdf
from lps.parsing import ParseError, load_doc_type, parse_markdown
from lps.provider import Budget, build_provider

router = APIRouter(tags=["ingest"])


@router.post("/ingest", response_model=IngestResult)
async def ingest(
    files: list[UploadFile] = File(..., description="PDF filings of one document type."),
    doc_type: str = Form(...),
    provider: str | None = Form(None),
    use_cache: bool = Form(True),
    dpi: int | None = Form(None),
) -> IngestResult:
    config, store, cache = context(provider, use_cache)
    backend = build_provider(config)
    # Two calls a page: one to read it, one in hand for a retry.
    budget = Budget(limit=max(4, 2 * sum(1 for _ in files) * 40))
    documents: list[IngestedDocument] = []

    for upload in files:
        payload = await upload.read()
        name = Path(upload.filename or "upload.pdf").name
        # A temporary directory, so an uploaded filing leaves nothing on the server
        # once it has been turned into markdown the client holds.
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / name
            path.write_bytes(payload)
            try:
                result = ingest_pdf(
                    path, backend, config=config, dpi=dpi, budget=budget,
                    cache=cache, recorder=store.runs, run_id=f"ingest-{path.stem[:24]}",
                )
            except UnreadablePDF as error:
                documents.append(
                    IngestedDocument(
                        filename=name, doc_id=path.stem, markdown="",
                        pages=[], warnings=[str(error)], degraded=True, parse_error=str(error),
                    )
                )
                continue

        # Parsed here only to tell the lawyer now whether it will learn, rather
        # than after they press the button.
        parse_error = ""
        try:
            parse_markdown(result.markdown, doc_id=path.stem, doc_type=doc_type)
        except ParseError as error:
            parse_error = str(error)

        documents.append(
            IngestedDocument(
                filename=name,
                doc_id=path.stem,
                markdown=result.markdown,
                pages=[
                    PageTranscript(
                        number=page.number,
                        source=page.source,
                        warning=page.warning,
                        characters=len(page.markdown),
                    )
                    for page in result.pages
                ],
                warnings=result.warnings,
                degraded=result.degraded,
                unreadable_regions=result.unreadable_regions,
                parse_error=parse_error,
            )
        )

    return IngestResult(documents=documents, calls_used=budget.used)


@router.get("/corpus/{doc_type}", response_model=list[ParsedSummary])
def read_corpus(doc_type: str) -> list[ParsedSummary]:
    """The sample filings on disk, parsed, for the 'learn from the corpus' path."""
    config, _, _ = context()
    try:
        docs = load_doc_type(config.corpus_dir, doc_type)
    except (FileNotFoundError, ParseError) as error:
        raise HTTPException(404, str(error)) from error

    return [
        ParsedSummary(
            doc_id=doc.doc_id,
            title=doc.title,
            sections=len(doc.sections),
            lines=sum(len(section.lines) for section in doc.sections),
            parties=list(doc.parties),
        )
        for doc in docs
    ]
