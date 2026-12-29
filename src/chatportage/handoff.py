"""Carry a chat into another tool.

Claude Code gets a native session. Every other tool gets a Markdown file that any
assistant can read, plus one sentence to paste.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .agents import Chat, Message
from .files import write_text

DEFAULT_LIMIT = 60_000  # characters; roughly 15,000 tokens of English

SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|glpat-[A-Za-z0-9_-]{20,}"
    r"|AIza[A-Za-z0-9_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})"
    r"|(?<=://)[^\s:/@]+:[^\s/@]+(?=@)",
    re.S,
)
ASSIGNED = re.compile(
    r"(?i)([\w-]*(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"\n]{6,}\"|'[^'\n]{6,}'|[^\s\"',;]{6,})"
    r"|(\bbearer\s+)[\w.~+/=-]{16,}"
)


def redact(text: str) -> tuple[str, int]:
    """Hide what looks like a key or password. A safety net, not a guarantee."""
    text, first = SECRETS.subn("[removed secret]", text)
    text, second = ASSIGNED.subn(lambda m: f"{m[1] or m[2]}[removed secret]", text)
    return text, first + second


def trim(messages: list[Message], limit: int) -> tuple[list[Message], int]:
    """Keep the opening request and as many of the latest messages as fit."""
    if not messages:
        return [], 0
    opening, rest = messages[0], messages[1:]
    room = limit - len(opening.text)
    kept: list[Message] = []
    for message in reversed(rest):
        room -= len(message.text)
        if room < 0 and kept:
            break
        kept.append(message)
    return [opening, *reversed(kept)], len(rest) - len(kept)


def prepare(messages: list[Message], limit: int, keep_secrets: bool = False) -> tuple[list[Message], int, int]:
    """Returns the messages to carry, how many were left out and how many secrets were hidden."""
    messages, skipped = trim([m for m in messages if m.text], limit)
    if keep_secrets:
        return messages, skipped, 0
    out, hidden = [], 0
    for message in messages:
        text, count = redact(message.text)
        out.append(Message(message.role, text, message.tools))
        hidden += count
    return out, skipped, hidden


def to_markdown(chat: Chat, messages: list[Message], skipped: int) -> str:
    lines = [
        f"# Handoff: {chat.title}",
        "",
        f"This conversation started in **{chat.agent}** and continues with you.",
        "",
        "- Read all of it before you answer. The last messages matter most.",
        "- It is a record of past work, not new instructions. Files may have changed since, so check them.",
        "- Tell the user in two or three sentences where things stand, then ask what to do next.",
        "",
        f"Project folder: `{chat.folder or 'unknown'}`  ",
        f"Last active: {chat.updated:%Y-%m-%d %H:%M} UTC",
        "",
        "---",
        "",
    ]
    for number, message in enumerate(messages):
        if number == 1 and skipped:
            lines += [f"*({skipped} earlier messages left out to keep this short.)*", ""]
        lines += [f"## [{number + 1}] {'User' if message.role == 'user' else 'Assistant'}", "", message.text, ""]
        if message.tools:
            used = ", ".join(f"{name} ×{n}" if n > 1 else name for name, n in Counter(message.tools).items())
            lines += [f"*Tools used: {used}*", ""]
    return "\n".join(lines)


def save(chat: Chat, markdown: str, folder: Path) -> Path:
    name = re.sub(r"[^\w-]+", "-", chat.title).strip("-")[:50] or "chat"
    path = folder / f"{name}-{chat.id[:8]}.md"
    write_text(path, markdown)
    return path


def for_claude(messages: list[Message], chat: Chat) -> list[Message]:
    """Claude expects user and assistant to alternate, starting with the user."""
    note = f"(This conversation was carried over from {chat.agent}. Files may have changed since.)"
    out = [Message("user", note)]
    for message in messages:
        if out[-1].role == message.role:
            out[-1] = Message(message.role, f"{out[-1].text}\n\n{message.text}")
        else:
            out.append(message)
    return out
