"""The model-call cache.

File-based rather than a table in the database so it can be committed to the
repo, which is what lets the eval suite and a recorded walkthrough run without
paying for live calls.
"""

from __future__ import annotations

import json
from pathlib import Path

from lps.storage.database import now


class FileCache:
    """Content-addressed cache of validated model output."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> str | None:
        """The cached output, or None. A damaged entry counts as a miss.

        Cache files are committed, so one of them can arrive truncated or
        hand-edited. Losing an entry costs one model call; crashing on it would
        cost the run.
        """
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text())
            return payload["output"]
        except (json.JSONDecodeError, KeyError, OSError):
            return None

    def put(self, key: str, value: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"key": key, "output": value, "at": now()}, indent=2))

    def size(self) -> int:
        return sum(1 for _ in self.directory.rglob("*.json"))


class NullCache:
    """Used when a run must neither read nor write the cache, e.g. a cold demo."""

    def get(self, key: str) -> str | None:
        return None

    def put(self, key: str, value: str) -> None:
        return None
