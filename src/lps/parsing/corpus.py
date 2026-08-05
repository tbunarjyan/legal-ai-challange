"""Loading documents off disk and deciding what type they are."""

from __future__ import annotations

from pathlib import Path

from lps.config import DOC_TYPES
from lps.schemas import ParsedDoc
from lps.parsing.markdown import ParseError, parse_markdown


def parse_file(path: Path, doc_type: str | None = None) -> ParsedDoc:
    resolved_type = doc_type or infer_doc_type(path)
    return parse_markdown(
        text=path.read_text(),
        doc_id=path.stem,
        doc_type=resolved_type,
        path=str(path),
    )


def infer_doc_type(path: Path) -> str:
    folder = path.parent.name
    for code, directory in DOC_TYPES.items():
        if directory == folder:
            return code
    # Fall back to the filename prefix, e.g. dps_001.md.
    prefix = path.stem.split("_")[0]
    if prefix in DOC_TYPES:
        return prefix
    raise ParseError(f"Cannot tell the document type of {path}.")


def load_corpus(corpus_dir: Path) -> dict[str, list[ParsedDoc]]:
    """All sample documents, grouped by document type code."""
    corpus: dict[str, list[ParsedDoc]] = {}
    for code, directory in DOC_TYPES.items():
        folder = corpus_dir / directory
        if not folder.exists():
            continue
        docs = [parse_file(path, code) for path in sorted(folder.glob("*.md"))]
        if docs:
            corpus[code] = docs
    if not corpus:
        raise ParseError(f"No sample documents found under {corpus_dir}.")
    return corpus


def load_doc_type(corpus_dir: Path, doc_type: str) -> list[ParsedDoc]:
    folder = corpus_dir / DOC_TYPES[doc_type]
    docs = [parse_file(path, doc_type) for path in sorted(folder.glob("*.md"))]
    if not docs:
        raise ParseError(f"No documents of type '{doc_type}' under {folder}.")
    return docs


def load_flat(folder: Path, doc_type: str) -> list[ParsedDoc]:
    """Every markdown file directly in `folder`, all of one declared type.

    What `lps ingest` writes: a flat directory of transcribed filings with no
    per-type sub-folder, so the type is stated by the caller rather than inferred
    from a path that carries no such information.
    """
    docs = [parse_file(path, doc_type) for path in sorted(folder.glob("*.md"))]
    if not docs:
        raise ParseError(f"No markdown documents in {folder}.")
    return docs
