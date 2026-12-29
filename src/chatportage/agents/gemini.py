"""Gemini CLI (~/.gemini/tmp/<project>/chats)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..files import read_json
from ..paths import home
from .base import Chat, Message, add, clean, first_line, from_seconds, json_lines, text_of


class Gemini:
    name = "gemini"

    def chats(self) -> Iterator[Chat]:
        for path in (home() / ".gemini" / "tmp").glob("*/chats/*.json*"):
            try:
                chat_id, entries = self._load(path)
            except (OSError, ValueError):
                continue
            prompt = next(
                (t for t in (clean(text_of(e.get("content"))) for e in entries if e.get("type") == "user") if t), ""
            )
            if prompt:
                try:
                    folder = (path.parent.parent / ".project_root").read_text(encoding="utf-8").strip()
                except OSError:
                    folder = ""
                yield Chat(
                    self.name,
                    chat_id or path.stem,
                    first_line(prompt),
                    folder,
                    from_seconds(path.stat().st_mtime),
                    path,
                )

    @staticmethod
    def _load(path: Path) -> tuple[str, list[dict[str, Any]]]:
        """Older versions write one JSON object, newer ones a JSONL log of updates."""
        if path.suffix == ".json":
            data = read_json(path)
            return data.get("sessionId", ""), data.get("messages") or []
        chat_id = ""
        entries: dict[Any, dict[str, Any]] = {}
        for line in json_lines(path):
            chat_id = chat_id or line.get("sessionId", "")
            update = line.get("$set") or {}
            if "messages" in update:
                entries = {}
            for entry in [*(update.get("messages") or []), *([line] if line.get("type") else [])]:
                entries[entry.get("id") or len(entries)] = entry
        return chat_id, list(entries.values())

    def messages(self, chat: Chat) -> list[Message]:
        out: list[Message] = []
        for entry in self._load(chat.source)[1]:
            if entry.get("type") == "user":
                add(out, "user", clean(text_of(entry.get("content"))))
            elif entry.get("type") == "gemini":
                tools = [t.get("name", "tool") for t in entry.get("toolCalls") or []]
                add(out, "assistant", text_of(entry.get("content")), tools)
        return out
