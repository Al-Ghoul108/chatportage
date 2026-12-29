"""The one shape every tool's chat is turned into."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol


@dataclass
class Message:
    role: str  # "user" or "assistant"
    text: str
    tools: list[str] = field(default_factory=list)  # names of the tools used, in order


@dataclass
class Chat:
    agent: str
    id: str
    title: str
    folder: str
    updated: datetime
    source: Path

    @property
    def ref(self) -> str:
        return f"{self.agent}:{self.id}"


class Agent(Protocol):
    name: str

    def chats(self) -> Iterator[Chat]: ...

    def messages(self, chat: Chat) -> list[Message]: ...


def from_seconds(value: float) -> datetime:
    return datetime.fromtimestamp(value, tz=timezone.utc)


def json_lines(path: Path, limit: int | None = None) -> Iterator[dict[str, Any]]:
    """Objects of a JSONL file. Skips broken lines, such as one still being written."""
    if not path.exists():  # deleted by its tool since we listed it
        return
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f):
            if limit is not None and number >= limit:
                return
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                yield value


def text_of(content: Any) -> str:
    """Plain text from a string or a list of {"text": ...} blocks."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str)]
        return "\n\n".join(p.strip() for p in parts if p.strip())
    return ""


# Text the tools add around what the user typed.
INJECTED = re.compile(
    r"<(system-reminder|task-notification|side-sessions-event|session_context|local-command-[a-z]+|command-[a-z]+)"
    r"\b[^>]*>.*?</\1>",
    re.S,
)
WRAPPER = re.compile(r"</?pasted_content\b[^>]*>")


def clean(text: str) -> str:
    return WRAPPER.sub("", INJECTED.sub("", text)).strip()


def first_line(text: str, length: int = 70) -> str:
    line = next((s.strip() for s in text.splitlines() if s.strip()), "")
    return line if len(line) <= length else line[: length - 1].rstrip() + "…"


def add(messages: list[Message], role: str, text: str, tools: list[str] | None = None) -> None:
    """Append, joining consecutive assistant steps into one turn."""
    if not text and not tools:
        return
    if role == "assistant" and messages and messages[-1].role == "assistant":
        last = messages[-1]
        last.text = "\n\n".join(t for t in (last.text, text) if t)
        last.tools += tools or []
    else:
        messages.append(Message(role, text, list(tools or [])))
