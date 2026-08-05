"""Terminal narration, and the hook the app watches a run through."""

from __future__ import annotations

import logging

from lps.observability import ENV_LEVEL, configured_level, describe_call, log, setup_logging
from lps.storage import Store


def test_setting_up_twice_does_not_double_every_line():
    """The CLI, the API's startup and the tests all configure logging independently."""
    setup_logging()
    first = list(log.handlers)
    setup_logging()

    assert log.handlers == first, "a second call must not add a second handler"


def test_the_environment_wins_over_the_config_file(monkeypatch):
    monkeypatch.setenv(ENV_LEVEL, "debug")
    assert configured_level() == logging.DEBUG

    monkeypatch.setenv(ENV_LEVEL, "not a level")
    assert configured_level() == logging.INFO, "an unreadable level falls back rather than crashing"


def test_a_watcher_sees_each_stage_and_is_dropped_afterwards(store: Store):
    seen = []
    store.runs.create("run-1", "learn", "dps")

    with store.runs.observing(seen.append):
        store.runs.record_stage("run-1", 0, "INGEST", "done", "2 document(s)")
        store.runs.record_stage("run-1", 1, "PARSE", "done", "20 sections parsed")
    store.runs.record_stage("run-1", 2, "ANNOTATE", "done", "after the block")

    assert [event.stage for event in seen] == ["INGEST", "PARSE"]
    assert seen[0].detail == "2 document(s)"
    assert len(store.runs.stages("run-1")) == 3, "every stage is still recorded either way"


def test_a_watcher_is_restored_rather_than_cleared(store: Store):
    """Nesting is possible in principle, and losing the outer watcher would be silent."""
    outer, inner = [], []
    store.runs.create("run-2", "learn", "dps")

    with store.runs.observing(outer.append):
        with store.runs.observing(inner.append):
            store.runs.record_stage("run-2", 0, "INGEST", "done")
        store.runs.record_stage("run-2", 1, "PARSE", "done")

    assert [event.stage for event in inner] == ["INGEST"]
    assert [event.stage for event in outer] == ["PARSE"]


def test_a_call_line_says_whether_it_was_paid_for():
    cached = describe_call("drafter", "gpt-5-nano", True, 0, 0, True, "")
    live = describe_call("drafter", "gpt-5-nano", False, 1, 1400, True, "")
    repaired = describe_call("drafter", "gpt-5-nano", False, 2, 2600, True, "")
    failed = describe_call("critic", "gpt-5-nano", False, 3, 900, False, "ValidationError: bad")

    assert "cached" in cached and "ms" not in cached
    assert "1400ms" in live and "attempts" not in live
    assert "2 attempts" in repaired, "a repair is the number worth seeing"
    assert "FAILED" in failed and "ValidationError" in failed
