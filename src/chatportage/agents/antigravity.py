"""Google Antigravity: the app, the IDE and the CLI (~/.gemini/antigravity*)."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..paths import deep, home
from .base import Chat, Message, add, first_line, from_seconds, json_lines, text_of

REQUEST = re.compile(r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.S)
METADATA = re.compile(r"<([A-Z_]{4,})>.*?</\1>", re.S)
FILE_URI = re.compile(r"file://[^\s\"',\]]+")


class Antigravity:
    name = "antigravity"

    def _roots(self) -> list[Path]:
        return [p for p in (home() / ".gemini").glob("antigravity*") if (p / "brain").is_dir()]

    def chats(self) -> Iterator[Chat]:
        for root in self._roots():
            details = self._details(root / "conversation_summaries.db")
            for folder in deep(root / "brain").iterdir():
                logs = folder / ".system_generated" / "logs"
                source = next(
                    (p for p in (logs / "transcript_full.jsonl", logs / "transcript.jsonl") if p.is_file()), None
                )
                if source is None:
                    continue
                title, workspace = details.get(folder.name, ("", ""))
                if not title:
                    prompts = (self._prompt(line) for line in json_lines(source, limit=20))
                    title = next((p for p in prompts if p), "")
                if title:
                    yield Chat(
                        self.name,
                        folder.name,
                        first_line(title),
                        workspace,
                        from_seconds(source.stat().st_mtime),
                        source,
                    )

    @staticmethod
    def _details(database: Path) -> dict[str, tuple[str, str]]:
        """Titles and workspaces, when the app has them indexed."""
        if not database.exists():
            return {}
        try:
            with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
                rows = db.execute(
                    "SELECT conversation_id, title, workspace_uris FROM conversation_summaries"
                ).fetchall()
        except sqlite3.Error:
            return {}
        out = {}
        for chat_id, title, uris in rows:
            uri = FILE_URI.search(uris or "")
            path = unquote(urlparse(uri.group()).path) if uri else ""
            out[chat_id] = (title or "", path[1:] if re.match(r"/[A-Za-z]:", path) else path)
        return out

    @staticmethod
    def _prompt(line: dict) -> str:
        if line.get("type") != "USER_INPUT":
            return ""
        text = text_of(line.get("content"))
        request = REQUEST.search(text)
        return (request.group(1) if request else METADATA.sub("", text)).strip()

    def messages(self, chat: Chat) -> list[Message]:
        out: list[Message] = []
        for line in json_lines(chat.source):
            if line.get("type") == "USER_INPUT":
                add(out, "user", self._prompt(line))
            elif line.get("type") == "PLANNER_RESPONSE":
                tools = [t.get("name", "tool") for t in line.get("tool_calls") or [] if isinstance(t, dict)]
                add(out, "assistant", text_of(line.get("content")), tools)
        return out
