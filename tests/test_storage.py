"""The store: versions, approval, and what a run leaves behind for an audit."""

from __future__ import annotations

from lps.provider import CallRecord
from lps.schemas import FixedSpan, SectionSpec, Support, Template

FULL = Support(count=2, total=2)


def template(version: int = 1, text: str = "- Award attorney's fees.") -> Template:
    return Template(
        template_id=f"dps-v{version}",
        doc_type="dps",
        version=version,
        sections=[
            SectionSpec(
                section_id="relief_sought",
                canonical_title="RELIEF SOUGHT",
                presence="required",
                support=FULL,
                order_index=0,
                content=[FixedSpan(element_id="relief_sought.00", text=text, support=FULL)],
            )
        ],
    )


def test_a_saved_template_survives_the_round_trip(store):
    original = template()
    store.templates.save(original)

    assert store.templates.get("dps-v1") == original


def test_approval_is_recorded_against_the_person_who_gave_it(store):
    store.templates.save(template())

    activated = store.templates.activate("dps-v1", "Tigran")

    assert (activated.status, activated.approved_by) == ("active", "Tigran")
    assert store.templates.get("dps-v1").status == "active"


def test_a_new_version_does_not_disturb_the_one_in_use(store):
    store.templates.save(template())
    store.templates.activate("dps-v1", "Tigran")
    store.templates.save(template(version=2, text="- Award attorney's fees and court costs."))

    assert store.templates.next_version("dps") == 3
    assert store.templates.latest("dps", status="active").template_id == "dps-v1"
    assert store.templates.latest("dps").template_id == "dps-v2"
    assert store.templates.get("dps-v1").sections[0].content[0].text == "- Award attorney's fees."


def test_a_run_keeps_its_stages_in_order_and_its_calls_for_inspection(store):
    store.runs.create("run-1", "generate", "dps")
    for position, stage in enumerate(["DRAFT", "VALIDATE", "AWAITING_REVIEW"]):
        store.runs.record_stage("run-1", position, stage, "ok")
    store.runs.record_call(
        CallRecord(
            run_id="run-1", role="drafter", model="fake", prompt_version="v1", prompt_hash="abc",
            cache_hit=False, attempts=1, latency_ms=3, ok=True,
        )
    )
    store.runs.finish("run-1", "awaiting_review", calls_used=1, summary="1 span")

    assert [row["stage"] for row in store.runs.stages("run-1")] == ["DRAFT", "VALIDATE", "AWAITING_REVIEW"]
    assert store.runs.get("run-1")["status"] == "awaiting_review"
    assert store.runs.calls("run-1")[0]["role"] == "drafter"
    assert [row["run_id"] for row in store.runs.list()] == ["run-1"]


def test_a_failed_call_keeps_its_error_and_a_slice_of_the_raw_reply(store):
    store.runs.create("run-2", "generate", "dps")
    store.runs.record_call(
        CallRecord(
            run_id="run-2", role="critic", model="fake", prompt_version="v1", prompt_hash="def",
            cache_hit=False, attempts=3, ok=False, latency_ms=9, error="ValidationError: bad", raw="not json",
        )
    )

    row = store.runs.calls("run-2")[0]

    assert (row["ok"], row["attempts"]) == (0, 3)
    assert "ValidationError" in row["error"]
    assert row["raw"] == "not json"
