"""Uploaded files to the markdown the system learns from.

  render     - PDF pages to images, at the lowest DPI a vision model can read.
  transcribe - one vision call per page, stitched into one document.

A lawyer uploads PDFs; everything above this package works on markdown. This is
where that gap is closed, and it is the only place in the system that knows what
a PDF is.
"""

from __future__ import annotations

from lps.ingestion.render import Page, UnreadablePDF, render_pages
from lps.ingestion.transcribe import Ingested, PageResult, ingest_pdf, stitch

__all__ = [
    "Ingested",
    "Page",
    "PageResult",
    "UnreadablePDF",
    "ingest_pdf",
    "render_pages",
    "stitch",
]
