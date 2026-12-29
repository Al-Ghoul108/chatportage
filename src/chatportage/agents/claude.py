"""Claude Code and the Code tab of Claude Desktop (~/.claude/projects)."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Iterator
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..files import read_json, write_json, write_text
from ..paths import deep, home
from .base import Chat, Message, add, clean, first_line, from_seconds, json_lines, text_of


class Claude:
    name = "claude"

    @property
    def root(self) -> Path:
        return deep(home() / ".claude" / "projects")

    def chats(self) -> Iterator[Chat]:
        for path in self.root.glob("*/*.jsonl"):
            folder, prompt = "", ""
            for line in json_lines(path, limit=60):
                folder = folder or line.get("cwd") or ""
                if line.get("type") == "user" and not prompt and not line.get("isMeta"):
                    prompt = clean(text_of((line.get("message") or {}).get("content")))
                if folder and prompt:
                    break
            if not prompt:
                continue
            title = ""
            with suppress(OSError, ValueError, AttributeError):
                title = read_json(path.with_suffix("") / "custom-title.json").get("customTitle") or ""
            yield Chat(
                self.name, path.stem, title or first_line(prompt), folder, from_seconds(path.stat().st_mtime), path
            )

    def messages(self, chat: Chat) -> list[Message]:
        out: list[Message] = []
        for line in json_lines(chat.source):
            role = line.get("type")
            if role not in ("user", "assistant") or line.get("isMeta") or line.get("isSidechain"):
                continue
            content = (line.get("message") or {}).get("content")
            tools = (
                [b.get("name", "tool") for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
                if isinstance(content, list)
                else []
            )
            add(out, role, clean(text_of(content)), tools)
        return out

    def create(self, messages: list[Message], folder: str, title: str) -> str:
        """Write a new native session and return its id."""
        session, parent = str(uuid.uuid4()), None
        start = datetime.now(timezone.utc) - timedelta(seconds=len(messages))
        lines = []
        for number, message in enumerate(messages):
            entry_id = str(uuid.uuid4())
            body: dict[str, object] = {"role": message.role, "content": message.text}
            if message.role == "assistant":
                body = {
                    "id": f"msg_{uuid.uuid4().hex[:24]}",
                    "type": "message",
                    "role": "assistant",
                    "model": "<synthetic>",
                    "content": [{"type": "text", "text": message.text}],
                    "stop_reason": "end_turn",
                    "stop_sequence": None,
                    "usage": {"input_tokens": 0, "output_tokens": 0},
                }
            when = (start + timedelta(seconds=number)).isoformat(timespec="milliseconds")
            lines.append(
                {
                    "parentUuid": parent,
                    "isSidechain": False,
                    "userType": "external",
                    "cwd": folder,
                    "sessionId": session,
                    "version": "2.1.0",
                    "type": message.role,
                    "message": body,
                    "uuid": entry_id,
                    "timestamp": when.replace("+00:00", "Z"),
                }
            )
            parent = entry_id
        lines.append({"type": "custom-title", "customTitle": title, "sessionId": session})
        project = re.sub(r"[^A-Za-z0-9]", "-", folder)
        text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        write_text(self.root / project / f"{session}.jsonl", text)
        write_json(self.root / project / session / "custom-title.json", {"customTitle": title})
        return session
