"""One SQLite file in WAL mode.

WAL matters because API request threads read while a job thread writes, and the
lock matters because agent calls run in a thread pool and all record through this
one connection.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from lps.storage.schema import SCHEMA


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(path), check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript(SCHEMA)
        self.connection.commit()
        self._lock = threading.RLock()

    def write(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self.connection.execute(sql, params)
            self.connection.commit()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.connection.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            return self.connection.execute(sql, params).fetchone()

    def close(self) -> None:
        self.connection.close()
