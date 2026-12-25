"""SQLite-backed conversations with cancellation and bounded context."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..config import db_path


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cancel: dict[str, threading.Event] = {}
        with closing(self._conn()) as c, c:
            c.execute("""CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, provider TEXT DEFAULT '',
                model TEXT DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, provider TEXT DEFAULT '', model TEXT DEFAULT '',
                created REAL NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created)")

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(str(self.path), timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock, closing(self._conn()) as c, c:
            rows = c.execute("SELECT * FROM sessions ORDER BY updated DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def create_session(self) -> dict[str, Any]:
        sid = uuid.uuid4().hex[:16]
        now = time.time()
        with self._lock, closing(self._conn()) as c, c:
            c.execute("INSERT INTO sessions (id,title,created,updated) VALUES (?,?,?,?)",
                      (sid, "新对话", now, now))
        return {"id": sid, "title": "新对话", "provider": "", "model": "",
                "created": now, "updated": now}

    def get_session(self, sid: str) -> dict[str, Any] | None:
        with self._lock, closing(self._conn()) as c, c:
            row = c.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            return dict(row) if row else None

    def delete_session(self, sid: str) -> bool:
        with self._lock, closing(self._conn()) as c, c:
            c.execute("DELETE FROM messages WHERE session_id=?", (sid,))
            cur = c.execute("DELETE FROM sessions WHERE id=?", (sid,))
            return cur.rowcount > 0

    def set_model(self, sid: str, provider: str, model: str) -> None:
        with self._lock, closing(self._conn()) as c, c:
            c.execute("UPDATE sessions SET provider=?, model=?, updated=? WHERE id=?",
                      (provider, model, time.time(), sid))

    def messages(self, sid: str, limit: int = 60) -> list[dict[str, Any]]:
        with self._lock, closing(self._conn()) as c, c:
            rows = c.execute("SELECT * FROM messages WHERE session_id=? ORDER BY created DESC LIMIT ?",
                             (sid, limit)).fetchall()
            return [dict(r) for r in reversed(rows)]

    def add_message(self, sid: str, role: str, content: str,
                    provider: str = "", model: str = "") -> dict[str, Any]:
        mid = uuid.uuid4().hex[:16]
        now = time.time()
        with self._lock, closing(self._conn()) as c, c:
            c.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?)",
                      (mid, sid, role, content, provider, model, now))
            if role == "user":
                title = content.strip().replace("\n", " ")[:32]
                c.execute("UPDATE sessions SET title=?, updated=? WHERE id=? AND title='新对话'",
                          (title, now, sid))
            else:
                c.execute("UPDATE sessions SET updated=? WHERE id=?", (now, sid))
        return {"id": mid, "session_id": sid, "role": role, "content": content,
                "provider": provider, "model": model, "created": now}

    def clear_cancel(self, sid: str) -> threading.Event:
        ev = threading.Event()
        with self._lock:
            self._cancel[sid] = ev
        return ev

    def cancel(self, sid: str) -> bool:
        with self._lock:
            ev = self._cancel.get(sid)
            if ev:
                ev.set()
                return True
            return False

    def export(self, sid: str) -> str:
        session = self.get_session(sid)
        if not session:
            return "{}"
        return json.dumps({"session": session, "messages": self.messages(sid, limit=10000)},
                          ensure_ascii=False, indent=2)
