"""OpenCode CLI and desktop app (one SQLite database, opened read-only)."""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

from ..paths import home
from .base import Chat, Message, add, clean, first_line, from_seconds, text_of


class OpenCode:
    name = "opencode"

    @property
    def database(self) -> Path:
        data = Path(os.environ.get("XDG_DATA_HOME") or home() / ".local" / "share")
        return data / "opencode" / "opencode.db"

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(f"{self.database.resolve().as_uri()}?mode=ro", uri=True, timeout=5)

    @staticmethod
    def _tables(db: sqlite3.Connection) -> set[str]:
        return {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def chats(self) -> Iterator[Chat]:
        if not self.database.exists():
            return
        with closing(self._open()) as db:
            seen = set()
            for table in ("session_v2", "session"):  # a chat can be in both while OpenCode migrates
                if table not in self._tables(db):
                    continue
                rows = db.execute(f"SELECT id, title, directory, time_updated FROM {table} WHERE parent_id IS NULL")
                for chat_id, title, folder, updated in rows:
                    if chat_id not in seen:
                        seen.add(chat_id)
                        yield Chat(
                            self.name,
                            chat_id,
                            first_line(title or "Untitled"),
                            folder,
                            from_seconds(updated / 1000),
                            self.database,
                        )

    def messages(self, chat: Chat) -> list[Message]:
        with closing(self._open()) as db:
            tables = self._tables(db)
            old = self._old(db, chat.id) if "part" in tables else []
            new = self._new(db, chat.id) if "session_message" in tables else []
        return max(new, old, key=lambda found: sum(len(m.text) for m in found))

    @staticmethod
    def _old(db: sqlite3.Connection, chat_id: str) -> list[Message]:
        out: list[Message] = []
        rows = db.execute(
            "SELECT m.id, m.data, p.data FROM message m JOIN part p ON p.message_id = m.id "
            "WHERE m.session_id = ? ORDER BY m.time_created, m.id, p.time_created, p.id",
            (chat_id,),
        )
        previous = None
        for message_id, message, part in rows:
            role, data = json.loads(message).get("role"), json.loads(part)
            if data.get("synthetic") or role not in ("user", "assistant"):
                continue
            if data.get("type") == "text":
                if role == "user" and previous == message_id and out and out[-1].role == "user":
                    out[-1].text += "\n\n" + data.get("text", "")
                else:
                    add(out, role, clean(data.get("text", "")))
            elif data.get("type") == "tool":
                add(out, role, "", [data.get("tool", "tool")])
            previous = message_id
        return out

    @staticmethod
    def _new(db: sqlite3.Connection, chat_id: str) -> list[Message]:
        parts: dict[str, list[dict[str, Any]]] = {}
        for message_id, data in db.execute(
            "SELECT message_id, data FROM session_part WHERE session_id = ? ORDER BY message_id, ordinal", (chat_id,)
        ):
            parts.setdefault(message_id, []).append(json.loads(data))
        out: list[Message] = []
        for message_id, kind, data in db.execute(
            "SELECT id, type, data FROM session_message WHERE session_id = ? ORDER BY seq", (chat_id,)
        ):
            body = json.loads(data)
            if kind == "user":
                add(out, "user", clean(body.get("text") or ""))
            elif kind == "assistant":
                content = [*(body.get("content") or []), *parts.get(message_id, [])]
                add(
                    out,
                    "assistant",
                    text_of([p for p in content if p.get("type") == "text"]),
                    [p.get("name", "tool") for p in content if p.get("type") == "tool"],
                )
        return out
