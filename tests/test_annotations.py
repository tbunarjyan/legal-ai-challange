"""What the annotator's side outputs are for.

The role labels drive alignment and are covered elsewhere. These are the other two
fields: the lines it copies out as not-to-be-reworded, and the oddities it notices
in the source filings.
"""

from __future__ import annotations

from lps.conflicts import CORPUS, SYNTHESIZER
from lps.induction import induce
from lps.induction.runner import protected_lines
from lps.parsing import parse_markdown
from lps.pipeline.learn import _lock_conflicts, _source_anomalies
from lps.schemas import DocAnnotation, SectionAnnotation, SynthesisResult
from lps.templating import annotator_locks, build_template

CLAUSE = "The dismissal is void pursuant to § 1 KSchG."

DOC = """# DISMISSAL PROTECTION SUIT

**Case No.:** DPS-2024-{n:03d}

## LEGAL GROUNDS
- {clause}
- The plaintiff seeks reinstatement with effect from {date}.
"""


def docs():
    return [
        parse_markdown(
            DOC.format(n=index, clause=CLAUSE, date=date),
            doc_id=f"dps_{index:03d}",
            doc_type="dps",
        )
        for index, date in enumerate(("June 30, 2026", "July 31, 2026"), start=1)
    ]


def annotations(parsed, *, protected: list[str] | None = None, anomalies: list[str] | None = None):
    return {
        doc.doc_id: DocAnnotation(
            doc_id=doc.doc_id,
            sections=[
                SectionAnnotation(
                    section_key=section.key,
                    role="legal_grounds" if "LEGAL" in section.title.upper() else "other",
                    protected_candidates=list(protected or []),
                    anomalies=list(anomalies or []),
                )
                for section in doc.sections
            ],
        )
        for doc in parsed
    }


def built(parsed, notes):
    induction = induce(parsed, notes)
    synthesis = SynthesisResult()
    template = build_template(induction, synthesis, template_id="dps-v1")
    return template, synthesis, induction


def test_a_line_flagged_by_one_annotator_counts_for_the_whole_corpus():
    parsed = docs()
    notes = annotations(parsed, protected=[f"- {CLAUSE}"])
    assert protected_lines(notes) == {f"- {CLAUSE}"}


def test_a_clause_the_annotator_protected_is_locked_though_the_synthesizer_never_asked():
    parsed = docs()
    template, synthesis, _ = built(parsed, annotations(parsed, protected=[f"- {CLAUSE}"]))

    clause = next(
        block for _, block in template.blocks() if getattr(block, "text", "") == f"- {CLAUSE}"
    )
    assert clause.protection == "locked"
    assert synthesis.locked_element_ids == [], "the synthesizer proposed nothing"


def test_the_same_clause_is_left_unlocked_when_nobody_flags_it():
    parsed = docs()
    template, _, _ = built(parsed, annotations(parsed))

    clause = next(
        block for _, block in template.blocks() if getattr(block, "text", "") == f"- {CLAUSE}"
    )
    assert clause.protection == "preferred"


def test_locking_on_the_annotators_reading_is_recorded_as_a_resolution():
    """Two agents read one clause differently; the corpus settles it and says so."""
    parsed = docs()
    template, synthesis, induction = built(parsed, annotations(parsed, protected=[f"- {CLAUSE}"]))

    overrides = annotator_locks(template, synthesis, induction.protected_lines)
    events = _lock_conflicts(overrides)

    assert [event.subject for event in events] == [overrides[0][0]]
    assert events[0].winner == CORPUS
    assert events[0].loser == SYNTHESIZER
    assert events[0].stage == "BUILD_TEMPLATE"


def test_an_oddity_in_a_source_filing_is_carried_out_of_the_run():
    parsed = docs()
    notes = annotations(parsed, anomalies=["cites a statute the other filings do not"])

    found = _source_anomalies(notes)

    assert {anomaly.doc_id for anomaly in found} == {"dps_001", "dps_002"}
    assert all(anomaly.note.startswith("cites a statute") for anomaly in found)


def test_a_clean_corpus_reports_no_anomalies():
    parsed = docs()
    assert _source_anomalies(annotations(parsed)) == []
