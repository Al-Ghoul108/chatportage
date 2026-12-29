"""Codex CLI and the Codex tab of ChatGPT Desktop (~/.codex/sessions)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..paths import deep, home
from .base import Chat, Message, add, first_line, from_seconds, json_lines, text_of

# Codex stores its own context as user messages that open with one of these.
INJECTED = ("<environment_context", "<user_instructions", "<permissions", "# AGENTS.md instructions")


class Codex:
    name = "codex"

    @property
    def root(self) -> Path:
        return deep(home() / ".codex" / "sessions")

    def chats(self) -> Iterator[Chat]:
        for path in self.root.rglob("rollout-*.jsonl"):
            chat_id, folder, prompt = "", "", ""
            for line in json_lines(path, limit=60):
                payload = line.get("payload") or {}
                if line.get("type") == "session_meta":
                    chat_id, folder = payload.get("id") or "", payload.get("cwd") or ""
                prompt = prompt or self._prompt(payload)
                if chat_id and prompt:
                    break
            if chat_id and prompt:
                yield Chat(self.name, chat_id, first_line(prompt), folder, from_seconds(path.stat().st_mtime), path)

    @staticmethod
    def _prompt(payload: dict) -> str:
        if payload.get("type") != "message" or payload.get("role") != "user":
            return ""
        text = text_of(payload.get("content"))
        return "" if text.startswith(INJECTED) else text

    def messages(self, chat: Chat) -> list[Message]:
        out: list[Message] = []
        for line in json_lines(chat.source):
            payload = line.get("payload") or {}
            if line.get("type") != "response_item":
                continue
            kind = payload.get("type")
            if kind == "message" and payload.get("role") == "assistant":
                add(out, "assistant", text_of(payload.get("content")))
            elif kind == "message":
                add(out, "user", self._prompt(payload))
            elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
                add(out, "assistant", "", [payload.get("name") or "shell"])
        return out
