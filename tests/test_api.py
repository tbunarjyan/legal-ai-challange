"""End-to-end tests for the HTTP surface the web app talks to.

What they cover is the behaviour a lawyer depends on and no unit test sees: that
learning refuses a single document, that the offline backend is the default, that a
learned template can be read in full and approved, that an example case drafts
without blockers, that the intake form is never asked for a value the document
computes, and that an edit is attributed before it is recorded.

Everything runs on the fake provider against a database in tmp_path, so the suite
stays offline and costs nothing.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from lps.api import create_app
from lps.api import deps
from lps.api.jobs import registry
from lps.config import PROVIDERS

# Generous because a learn run on the fake provider still parses, annotates and
# induces across the whole corpus.
JOB_TIMEOUT = 180.0


@pytest.fixture
def client(monkeypatch, tmp_path: Path):
    """A client whose server writes to a database of its own.

    The store is a process-wide singleton keyed by path, so it has to be cleared
    around each test or the second test would reuse the first one's database.
    """
    monkeypatch.setattr("lps.config.Config.data_dir", property(lambda self: tmp_path))
    monkeypatch.setattr("lps.config.Config.cache_dir", property(lambda self: tmp_path / "cache"))
    deps.close_stores()
    with TestClient(create_app()) as test_client:
        yield test_client
    deps.close_stores()


def run_job(client: TestClient, path: str, body: dict[str, Any]) -> dict[str, Any]:
    """Start a job and wait for it, returning its finished state.

    Polls rather than reading the SSE stream because what is under test here is
    the run, not the transport; the stream is covered separately below.
    """
    started = client.post(path, json=body)
    assert started.status_code == 200, started.text
    job_id = started.json()["job_id"]

    deadline = time.monotonic() + JOB_TIMEOUT
    while time.monotonic() < deadline:
        state = client.get(f"/api/jobs/{job_id}").json()
        if state["status"] != "running":
            assert state["status"] == "done", state["error"]
            return state
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} did not finish within {JOB_TIMEOUT}s")


def learn_dps(client: TestClient) -> dict[str, Any]:
    return run_job(client, "/api/learn", {"doc_type": "dps", "provider": "fake"})["result"]


# --- the shape of the system ---------------------------------------------


def test_the_api_answers_before_anything_has_been_learned(client: TestClient):
    """Every list endpoint an empty UI hits should answer, not fail."""
    for path in ("/api/health", "/api/settings", "/api/providers", "/api/templates", "/api/documents", "/api/runs"):
        response = client.get(path)
        assert response.status_code == 200, f"{path}: {response.text}"


def test_every_configured_backend_is_offered_and_the_offline_one_is_default(client: TestClient):
    settings = client.get("/api/settings").json()
    offered = [backend["name"] for backend in client.get("/api/providers").json()]

    assert offered == list(PROVIDERS)
    assert settings["providers"] == list(PROVIDERS)
    assert settings["offline_provider"] == "fake", "the offline provider is the safe default"


def test_a_backend_reports_whether_it_could_actually_run(client: TestClient):
    """The picker greys out a backend with no key, so it needs this per backend."""
    backends = {backend["name"]: backend for backend in client.get("/api/providers").json()}

    assert backends["fake"]["needs_key"] is False
    assert backends["openai"]["needs_key"] is True
    assert backends["openai"]["api_key_env"] == "OPENAI_API_KEY"


def test_screens_that_need_a_template_get_an_empty_list_not_an_error(client: TestClient):
    assert client.get("/api/templates").json() == []
    assert client.get("/api/templates?doc_type=dps").json() == []
    assert client.get("/api/templates/nonexistent").status_code == 404


# --- learning -------------------------------------------------------------


def test_learning_refuses_a_single_document(client: TestClient):
    response = client.post(
        "/api/learn",
        json={
            "doc_type": "dps",
            "source": "uploads",
            "provider": "fake",
            "documents": [{"doc_id": "only", "markdown": "# A FILING\n\n## CLAIM\nOne document.\n"}],
        },
    )

    assert response.status_code == 422
    assert "At least two documents" in response.text


def test_learning_reports_a_template_and_its_coverage(client: TestClient):
    result = learn_dps(client)

    assert result["template"]["doc_type"] == "dps"
    assert result["template"]["status"] == "draft", "a fresh template waits for a lawyer"
    assert result["template"]["sections"] > 0
    assert result["template"]["variables"] > 0
    assert result["template"]["locked_spans"] > 0
    assert 0.0 <= result["mean_coverage"] <= 1.0
    assert len(result["template"]["learned_from"]) >= 2, "the pattern comes from several documents"


def test_learning_narrates_its_stages_while_it_runs(client: TestClient):
    """The stage timeline is the useful part of watching, so it must be published."""
    started = client.post("/api/learn", json={"doc_type": "dps", "provider": "fake"})
    job_id = started.json()["job_id"]

    with client.stream("GET", f"/api/jobs/{job_id}/events") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        frames = "".join(stream.iter_text())

    for stage in ("INGEST", "ANNOTATE", "SYNTHESIZE", "AWAITING_REVIEW"):
        assert stage in frames, f"{stage} was not reported to the stream"
    assert "event: done" in frames, "the stream ends itself rather than leaving the browser waiting"


def test_a_learned_template_can_be_read_in_full_and_approved(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]

    full = client.get(f"/api/templates/{template_id}").json()
    assert full["sections"], "the review screen needs the whole template, not a summary"
    assert full["status"] == "draft"

    approved = client.post(f"/api/templates/{template_id}/approve", json={"approved_by": "Tigran"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "active"
    assert approved.json()["approved_by"] == "Tigran"


def test_approval_needs_a_name_because_it_is_recorded(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]

    response = client.post(f"/api/templates/{template_id}/approve", json={"approved_by": "   "})

    assert response.status_code == 422
    assert "needs a name" in response.text


def split_wording(template: dict[str, Any]) -> tuple[str, list[str]]:
    """A flagged fixed span and the wordings the corpus used for it."""
    for section in template["sections"]:
        for element in section["content"]:
            if element["kind"] == "fixed" and len(element["variants"]) > 1:
                return element["element_id"], element["variants"]
    raise AssertionError("the sample corpus disagrees on some wording; the review screen needs one")


def test_a_reviewer_can_settle_a_wording_the_corpus_disagreed_on(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]
    full = client.get(f"/api/templates/{template_id}").json()
    element_id, variants = split_wording(full)
    other = variants[-1]

    response = client.post(
        f"/api/templates/{template_id}/wording",
        json={"element_id": element_id, "text": other, "chosen_by": "Tigran"},
    )

    assert response.status_code == 200, response.text
    settled = next(
        element
        for section in response.json()["sections"]
        for element in section["content"]
        if element["element_id"] == element_id
    )
    assert settled["text"] == other
    assert settled["chosen_by"] == "Tigran", "the choice is attributable, not anonymous"
    assert settled["needs_review"] is False, "the flag is answered, so it stops asking"
    assert other in settled["variants"], "the alternatives stay as evidence of what varied"


def test_a_wording_the_corpus_never_used_is_refused(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]
    element_id, _ = split_wording(client.get(f"/api/templates/{template_id}").json())

    response = client.post(
        f"/api/templates/{template_id}/wording",
        json={"element_id": element_id, "text": "Whatever the lawyer felt like", "chosen_by": "Tigran"},
    )

    assert response.status_code == 422
    assert "never written that way" in response.text


def test_an_active_template_is_not_rewritten_in_place(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]
    element_id, variants = split_wording(client.get(f"/api/templates/{template_id}").json())
    client.post(f"/api/templates/{template_id}/approve", json={"approved_by": "Tigran"})

    response = client.post(
        f"/api/templates/{template_id}/wording",
        json={"element_id": element_id, "text": variants[-1], "chosen_by": "Tigran"},
    )

    assert response.status_code == 409
    assert "never rewritten" in response.text


# --- generating -----------------------------------------------------------


def test_generating_from_an_example_case_produces_a_document_with_no_blockers(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]
    example = client.get("/api/examples/dps").json()[0]

    result = run_job(
        client,
        "/api/generate",
        {
            "template_id": template_id,
            "provider": "fake",
            "values": example["values"],
            "narrative": example["narrative"],
            "include_optional": example["include_optional"],
        },
    )["result"]

    checks = result["validation"]["results"]
    blockers = [check for check in checks if not check["passed"] and check["severity"] == "blocker"]

    assert result["rendered"]["text"].strip(), "a document was rendered"
    assert checks, "the document was checked"
    assert blockers == [], "an example case should draft cleanly"
    assert result["document_id"]

    stored = client.get(f"/api/documents/{result['document_id']}")
    assert stored.status_code == 200
    assert stored.json()["rendered"]["text"] == result["rendered"]["text"]


def test_the_intake_form_is_not_asked_for_a_value_the_document_computes(client: TestClient):
    """A computed total is derived at render time; asking for it invites a mismatch."""
    result = run_job(client, "/api/learn", {"doc_type": "cfd", "provider": "fake"})["result"]
    template = client.get(f"/api/templates/{result['template']['template_id']}").json()

    asked = {name for name, variable in template["variables"].items() if not variable["computed"]}
    computed = {name for name, variable in template["variables"].items() if variable["computed"]}

    assert asked, "the intake form has fields"
    assert {"subtotal_amount", "total_damages"} <= computed, "the totals are derived, not entered"
    assert not asked & computed


def test_generating_against_an_unknown_template_says_so(client: TestClient):
    response = client.post("/api/generate", json={"template_id": "nope", "provider": "fake"})

    assert response.status_code == 404
    assert "No template" in response.text


# --- review and the feedback loop ----------------------------------------


def test_an_edit_is_attributed_to_a_template_element_before_it_is_saved(client: TestClient):
    document_id = _generate_dps(client)
    rendered = client.get(f"/api/documents/{document_id}").json()["rendered"]
    edited = rendered["text"].replace("Labor Court", "Regional Labor Court", 1)

    preview = client.post(f"/api/documents/{document_id}/attributions", json={"final_text": edited})

    assert preview.status_code == 200
    assert preview.json(), "an edit lands on some element"
    assert all(edit["element_id"] for edit in preview.json())
    assert client.get(f"/api/documents/{document_id}").json()["document"]["has_final_text"] is False


def test_saving_the_filed_text_records_it_and_proposes_amendments(client: TestClient):
    document_id = _generate_dps(client)
    rendered = client.get(f"/api/documents/{document_id}").json()["rendered"]
    edited = rendered["text"].replace("Labor Court", "Regional Labor Court", 1)

    saved = client.put(f"/api/documents/{document_id}/final", json={"final_text": edited})

    assert saved.status_code == 200
    assert saved.json()["attributions"]
    assert client.get(f"/api/documents/{document_id}").json()["document"]["has_final_text"] is True
    assert any(document["document_id"] == document_id for document in client.get("/api/documents").json())


def test_a_paragraph_the_lawyer_adds_is_reported_rather_than_refused(client: TestClient):
    """A hunk that lands outside every element has no element id, and is still shown."""
    document_id = _generate_dps(client)
    rendered = client.get(f"/api/documents/{document_id}").json()["rendered"]
    edited = f"{rendered['text']}\n\nA paragraph the template never provided for.\n"

    preview = client.post(f"/api/documents/{document_id}/attributions", json={"final_text": edited})

    assert preview.status_code == 200
    unplaced = [edit for edit in preview.json() if edit["kind"] == "unattributed"]
    assert unplaced, "an addition past the end of the document belongs to no element"
    assert unplaced[0]["element_id"] == ""

    saved = client.put(f"/api/documents/{document_id}/final", json={"final_text": edited})
    assert saved.status_code == 200


def test_a_corrected_value_is_reported_against_its_slot(client: TestClient):
    template_id = learn_dps(client)["template"]["template_id"]
    document_id = _generate_dps(client, template_id=template_id)
    rendered = client.get(f"/api/documents/{document_id}").json()["rendered"]
    edited = rendered["text"].replace("Labor Court", "Regional Labor Court", 1)

    saved = client.put(f"/api/documents/{document_id}/final", json={"final_text": edited})

    corrections = client.get(f"/api/templates/{template_id}/slot-corrections")
    assert corrections.status_code == 200
    assert corrections.json() == saved.json()["slot_corrections"]


def test_one_edit_does_not_reach_the_promotion_threshold(client: TestClient):
    """A single lawyer's single change is not yet the firm's practice."""
    template_id = learn_dps(client)["template"]["template_id"]
    document_id = _generate_dps(client, template_id=template_id)
    rendered = client.get(f"/api/documents/{document_id}").json()["rendered"]
    client.put(
        f"/api/documents/{document_id}/final",
        json={"final_text": rendered["text"].replace("Labor Court", "Regional Labor Court", 1)},
    )

    promoted = client.post(f"/api/templates/{template_id}/amendments/promote", json={"force_ids": []})

    assert promoted.status_code == 200
    assert promoted.json() is None, "nothing met the threshold, which is not an error"


# --- the audit trail ------------------------------------------------------


def test_a_run_is_auditable_down_to_the_model_calls(client: TestClient):
    state = run_job(client, "/api/learn", {"doc_type": "dps", "provider": "fake"})
    run_id = state["run_id"]

    runs = client.get("/api/runs").json()
    assert any(row["run_id"] == run_id for row in runs)

    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["run"]["kind"] == "learn"
    assert [stage["stage"] for stage in detail["stages"]], "the stage timeline is durable, not just streamed"
    assert detail["calls"], "every model call is recorded"
    assert all(call["role"] and call["model"] for call in detail["calls"])


def test_an_unknown_job_is_a_404_that_explains_itself(client: TestClient):
    response = client.get("/api/jobs/deadbeef")

    assert response.status_code == 404
    assert "do not survive a restart" in response.text


# --- the corpus -----------------------------------------------------------


def test_the_corpus_can_be_listed_before_learning_from_it(client: TestClient):
    summaries = client.get("/api/corpus/dps").json()

    assert len(summaries) >= 2
    assert all(summary["doc_id"] and summary["sections"] > 0 for summary in summaries)


def test_example_cases_are_offered_for_prefilling(client: TestClient):
    examples = client.get("/api/examples/dps").json()

    assert examples
    assert all(example["doc_type"] == "dps" and example["values"] for example in examples)
    assert client.get("/api/examples/nosuchtype").json() == []


def _generate_dps(client: TestClient, template_id: str | None = None) -> str:
    """A generated document to review, from the first example case."""
    if template_id is None:
        template_id = learn_dps(client)["template"]["template_id"]
    example = client.get("/api/examples/dps").json()[0]
    result = run_job(
        client,
        "/api/generate",
        {
            "template_id": template_id,
            "provider": "fake",
            "values": example["values"],
            "narrative": example["narrative"],
            "include_optional": example["include_optional"],
        },
    )["result"]
    return result["document_id"]


@pytest.fixture(autouse=True)
def _forget_jobs():
    """Jobs live in a module-level registry, so a test should not see another's."""
    yield
    registry._jobs.clear()
