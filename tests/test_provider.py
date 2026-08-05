"""The call contract: JSON extraction, validation, repair, budget, cache, trace."""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from lps.provider import (
    Budget,
    BudgetExceeded,
    CallRecord,
    ContractError,
    call_json,
    extract_json,
)
from lps.storage import FileCache


class Answer(BaseModel):
    element_id: str
    text: str


class ScriptedProvider:
    """Returns the next canned reply per call, so the ladder can be observed."""

    name = "scripted"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, role: str, prompt: str, payload: dict, model: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0) if self.replies else "{}"


class Trace:
    def __init__(self) -> None:
        self.records: list[CallRecord] = []

    def record_call(self, record: CallRecord) -> None:
        self.records.append(record)


VALID = '{"element_id": "d.00", "text": "ok"}'


def call(config, provider, **kwargs):
    return call_json(provider, "drafter", {"element_id": "d.00"}, Answer, config=config, **kwargs)


def test_json_is_found_inside_a_fence_or_prose():
    assert extract_json(f"Here you go:\n```json\n{VALID}\n```\nHope that helps.") == VALID
    assert extract_json(f"Sure. {VALID} Let me know.") == VALID
    assert '"b": {"c": 1}' in extract_json('prose {"a": 1, "b": {"c": 1}} more')


def test_a_string_containing_a_brace_does_not_end_the_object():
    assert extract_json('{"text": "a } brace"}') == '{"text": "a } brace"}'


@pytest.mark.parametrize("reply", ["no json here", '{"unterminated": '])
def test_unparseable_output_is_refused(reply):
    with pytest.raises(ContractError):
        extract_json(reply)


def test_a_valid_first_reply_is_returned_and_recorded(config):
    provider = ScriptedProvider(VALID)
    trace = Trace()

    answer = call(config, provider, recorder=trace)

    assert answer.text == "ok"
    assert len(provider.prompts) == 1
    assert trace.records[0].ok and trace.records[0].attempts == 1
    assert trace.records[0].cache_hit is False


def test_malformed_output_is_repaired_with_the_error_carried_back(config):
    provider = ScriptedProvider("sorry, no JSON", VALID)

    answer = call(config, provider)

    assert answer.text == "ok"
    assert len(provider.prompts) == 2
    assert "was not usable" in provider.prompts[1]
    assert "ContractError" in provider.prompts[1], "the actual failure is carried back"


def test_an_answer_that_fits_the_schema_but_omits_what_was_asked_is_repaired(config):
    """A cheap model returns a well-formed object with the substance left out.

    No schema can describe "you did not actually name anything", so the caller says
    it and the same repair ladder handles it.
    """
    provider = ScriptedProvider('{"element_id": "d.00", "text": ""}', VALID)

    answer = call(
        config,
        provider,
        check=lambda result: "" if result.text else "`text` is empty; write the passage.",
    )

    assert answer.text == "ok"
    assert len(provider.prompts) == 2
    assert "write the passage" in provider.prompts[1]


def test_an_answer_that_never_becomes_usable_raises(config):
    provider = ScriptedProvider(*[VALID] * 4)

    with pytest.raises(ContractError) as error:
        call(config, provider, check=lambda result: "never satisfied")

    assert "never satisfied" in str(error.value)


def test_output_that_never_validates_raises_rather_than_returning_a_guess(config):
    provider = ScriptedProvider('{"wrong": 1}', '{"wrong": 2}', '{"wrong": 3}', '{"wrong": 4}')
    trace = Trace()

    with pytest.raises(ContractError) as error:
        call(config, provider, recorder=trace)

    assert "failed to return valid Answer" in str(error.value)
    assert trace.records[0].ok is False
    assert trace.records[0].attempts >= 2


def test_the_budget_counts_attempts_and_stops_the_run(config):
    provider = ScriptedProvider("not json", "still not json")

    with pytest.raises(BudgetExceeded):
        call(config, provider, budget=Budget(limit=1))


def test_a_cache_hit_returns_without_calling_the_provider(config, tmp_path):
    cache = FileCache(tmp_path / "cache")
    provider = ScriptedProvider(VALID)

    first = call(config, provider, cache=cache)
    trace = Trace()
    second = call(config, ScriptedProvider(), cache=cache, recorder=trace)

    assert first == second
    assert trace.records[0].cache_hit is True


def test_a_cached_reply_that_no_longer_fits_the_schema_is_refused(config, tmp_path):
    """Prompts and schemas change; a stale entry must not be smuggled through."""
    cache = FileCache(tmp_path / "cache")
    call(config, ScriptedProvider(VALID), cache=cache)
    entry = next(path for path in (tmp_path / "cache").rglob("*.json"))
    entry.write_text(json.dumps({"output": '{"element_id": "d.00"}'}))

    with pytest.raises(ContractError) as error:
        call(config, ScriptedProvider(VALID), cache=cache)

    assert "no longer matches its schema" in str(error.value)


def test_the_offline_provider_and_a_live_one_never_share_cache_entries(config, tmp_path):
    """Otherwise a live run reads the stand-in's answers and looks like it ran."""
    cache = FileCache(tmp_path / "cache")
    call(config, ScriptedProvider(VALID), cache=cache)

    live = ScriptedProvider('{"element_id": "d.00", "text": "from a real model"}')
    live.name = "cursor"
    answer = call_json(live, "drafter", {"element_id": "d.00"}, Answer, config=config, cache=cache)

    assert answer.text == "from a real model"
    assert len(live.prompts) == 1, "the live provider was actually called"


def test_a_damaged_cache_entry_is_a_miss_rather_than_a_crash(config, tmp_path):
    cache = FileCache(tmp_path / "cache")
    call(config, ScriptedProvider(VALID), cache=cache)
    entry = next(path for path in (tmp_path / "cache").rglob("*.json"))
    entry.write_text("{ truncated")

    assert call(config, ScriptedProvider(VALID), cache=cache).text == "ok"
