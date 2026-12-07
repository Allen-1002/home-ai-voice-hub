"""Long-term memory: remembered facts, conversation transcripts and summaries (SQLite)."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started REAL NOT NULL,
    ended REAL,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    ts REAL NOT NULL
);
"""


class Memory:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    # facts
    def add_fact(self, text: str) -> int:
        return int(self._exec("INSERT INTO facts(text, created) VALUES (?, ?)", (text.strip(), time.time())).lastrowid)

    def delete_fact(self, fact_id: int) -> bool:
        return self._exec("DELETE FROM facts WHERE id = ?", (fact_id,)).rowcount > 0

    def list_facts(self, limit: int = 100) -> list[tuple[int, str]]:
        rows = self._exec("SELECT id, text FROM facts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return list(reversed(rows))

    # conversations
    def start_conversation(self) -> int:
        return int(self._exec("INSERT INTO conversations(started) VALUES (?)", (time.time(),)).lastrowid)

    def add_message(self, conversation_id: int, role: str, text: str) -> None:
        text = text.strip()
        if text:
            self._exec(
                "INSERT INTO messages(conversation_id, role, text, ts) VALUES (?, ?, ?, ?)",
                (conversation_id, role, text, time.time()),
            )

    def transcript(self, conversation_id: int, limit: int | None = None) -> list[tuple[str, str]]:
        rows = self._exec(
            "SELECT role, text FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
            (conversation_id, limit or -1),
        ).fetchall()
        return list(reversed(rows))

    def end_conversation(self, conversation_id: int, summary: str | None) -> None:
        self._exec("UPDATE conversations SET ended = ?, summary = ? WHERE id = ?", (time.time(), summary, conversation_id))

    def recent_summaries(self, limit: int = 3) -> list[tuple[float, str]]:
        rows = self._exec(
            "SELECT started, summary FROM conversations WHERE summary IS NOT NULL AND summary != '' "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return list(reversed(rows))
