"""Shared fixtures.

Everything runs on the fake provider and a throwaway database, so the suite is
offline, deterministic and never touches `data/lps.db`. Learning is session
scoped because both document types are learned once and reused by many tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from lps.config import Config, load_config
from lps.parsing import load_doc_type, parse_markdown
from lps.pipeline import LearnResult, learn
from lps.schemas import CaseFacts, ParsedDoc, Template
from lps.storage import NullCache, Store

DOC_TYPES = ("dps", "cfd")
EXAMPLES = {"dps": "examples/dps_neumann.yaml", "cfd": "examples/cfd_nordwerft.yaml"}

# A miniature filing in the shape of the corpus, for the tests that need a
# document rather than a corpus.
SAMPLE_TEXT = """# DISMISSAL PROTECTION SUIT

**Case No.:** DPS-2024-001
**Court:** Labor Court Munich

---

## PLAINTIFF
**Name:** Maria Schmidt
**Employee ID:** EMP-2019-0847

## STATEMENT OF CLAIM

### I. FACTUAL BACKGROUND

1. **Employment Relationship**
   - Employed as a Senior Software Developer from June 1, 2019.

### Documents Attached:
- A. Employment Contract dated May 20, 2019
"""


@dataclass
class Learned:
    """A learned template plus the documents and facts that belong with it."""

    result: LearnResult
    docs: list[ParsedDoc]
    facts: CaseFacts

    @property
    def template(self) -> Template:
        return self.result.template


@pytest.fixture(scope="session")
def config() -> Config:
    return load_config(provider="fake")


@pytest.fixture
def sample_text() -> str:
    return SAMPLE_TEXT


@pytest.fixture
def sample_doc() -> ParsedDoc:
    return parse_markdown(SAMPLE_TEXT, doc_id="dps_001", doc_type="dps")


@pytest.fixture
def store(tmp_path: Path) -> Store:
    store = Store(tmp_path / "test.db")
    yield store
    store.close()


@pytest.fixture(scope="session")
def learned(config: Config, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Learned]:
    store = Store(tmp_path_factory.mktemp("learned") / "learned.db")
    try:
        out: dict[str, Learned] = {}
        for code in DOC_TYPES:
            docs = load_doc_type(config.corpus_dir, code)
            result = learn(docs, config=config, store=store, cache=NullCache())
            out[code] = Learned(result=result, docs=docs, facts=read_facts(config, code))
        return out
    finally:
        store.close()


@pytest.fixture(scope="session")
def dps(learned: dict[str, Learned]) -> Learned:
    return learned["dps"]


@pytest.fixture(scope="session")
def cfd(learned: dict[str, Learned]) -> Learned:
    return learned["cfd"]


def read_facts(config: Config, doc_type: str) -> CaseFacts:
    payload = yaml.safe_load((config.root / EXAMPLES[doc_type]).read_text())
    return CaseFacts(
        doc_type=payload["doc_type"],
        values={key: str(value) for key, value in (payload.get("values") or {}).items()},
        narrative={key: str(value) for key, value in (payload.get("narrative") or {}).items()},
        include_optional=list(payload.get("include_optional") or []),
    )
