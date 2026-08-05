"""The parser: headings, key-value blocks, parties, and failing loudly."""

from __future__ import annotations

import pytest

from lps.parsing import ParseError, normalise_key, parse_markdown, strip_ordinal


@pytest.fixture
def doc(sample_doc):
    return sample_doc


def test_title_and_header_metadata(doc):
    assert doc.title == "DISMISSAL PROTECTION SUIT"
    assert doc.metadata == {"case_no": "DPS-2024-001", "court": "Labor Court Munich"}
    assert doc.labels["case_no"] == "Case No."


def test_sections_keep_order_and_level(doc):
    keys = [(section.key, section.level) for section in doc.sections]
    assert keys == [
        ("plaintiff", 2),
        ("statement_of_claim", 2),
        ("factual_background", 3),
        ("documents_attached", 3),
    ]


def test_party_fields_are_structured(doc):
    assert doc.parties["plaintiff"] == {"name": "Maria Schmidt", "employee_id": "EMP-2019-0847"}


def test_lines_are_stripped_and_numbered(doc):
    background = next(s for s in doc.sections if s.key == "factual_background")
    assert background.lines[0].text == "1. **Employment Relationship**"
    assert background.lines[1].text.startswith("- Employed as a Senior")
    assert background.lines[0].number < background.lines[1].number


def test_separators_and_blank_lines_are_dropped(doc):
    assert all(line.text != "---" for section in doc.sections for line in section.lines)


def test_ordinal_is_stripped_for_alignment_but_colon_survives_in_the_title():
    assert normalise_key("III. RELIEF SOUGHT") == "relief_sought"
    assert normalise_key("Documents Attached:") == "documents_attached"
    assert strip_ordinal("I. FACTUAL BACKGROUND") == "FACTUAL BACKGROUND"
    assert strip_ordinal("Documents Attached:") == "Documents Attached:"


def test_a_document_without_headings_fails_loudly():
    with pytest.raises(ParseError):
        parse_markdown("Just a paragraph of prose.", doc_id="x", doc_type="dps")
