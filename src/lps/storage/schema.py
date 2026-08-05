"""The SQLite schema. One file, created on connect."""

from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS templates (
    template_id TEXT PRIMARY KEY,
    doc_type    TEXT NOT NULL,
    version     INTEGER NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    body        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    doc_type    TEXT NOT NULL,
    status      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    calls_used  INTEGER DEFAULT 0,
    summary     TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS run_stages (
    run_id   TEXT NOT NULL,
    position INTEGER NOT NULL,
    stage    TEXT NOT NULL,
    status   TEXT NOT NULL,
    detail   TEXT DEFAULT '',
    at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calls (
    run_id         TEXT NOT NULL,
    role           TEXT NOT NULL,
    model          TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    prompt_hash    TEXT NOT NULL,
    cache_hit      INTEGER NOT NULL,
    attempts       INTEGER NOT NULL,
    latency_ms     INTEGER NOT NULL,
    ok             INTEGER NOT NULL,
    error          TEXT DEFAULT '',
    raw            TEXT DEFAULT '',
    at             TEXT NOT NULL
);

-- Every resolution the ranking applied, kept with the run rather than only
-- returned to the caller: "why is this wording not the one the model proposed"
-- is a question asked long after the job response is gone.
CREATE TABLE IF NOT EXISTS run_conflicts (
    run_id  TEXT NOT NULL,
    stage   TEXT NOT NULL,
    winner  TEXT NOT NULL,
    loser   TEXT NOT NULL,
    subject TEXT NOT NULL,
    reason  TEXT NOT NULL,
    rank    INTEGER NOT NULL,
    at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    run_id      TEXT NOT NULL,
    template_id TEXT NOT NULL,
    doc_type    TEXT NOT NULL,
    facts       TEXT NOT NULL,
    generated   TEXT NOT NULL,
    -- The full RenderedDoc, provenance included, so a lawyer's edits can be
    -- attributed back to template elements long after the run.
    rendered    TEXT NOT NULL,
    final       TEXT DEFAULT '',
    validation  TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS amendments (
    amendment_id TEXT PRIMARY KEY,
    template_id  TEXT NOT NULL,
    element_id   TEXT NOT NULL,
    before       TEXT NOT NULL,
    after        TEXT NOT NULL,
    support      INTEGER NOT NULL,
    status       TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

-- A lawyer correcting a filled value is not a template change: the wording was
-- right and the input was wrong. Kept so a value corrected again and again points
-- at the intake field that keeps arriving wrong.
CREATE TABLE IF NOT EXISTS slot_corrections (
    template_id TEXT NOT NULL,
    element_id  TEXT NOT NULL,
    before      TEXT NOT NULL,
    after       TEXT NOT NULL,
    at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS style_feedback (
    template_id TEXT NOT NULL,
    element_id  TEXT NOT NULL,
    before      TEXT NOT NULL,
    after       TEXT NOT NULL,
    at          TEXT NOT NULL
);
"""
