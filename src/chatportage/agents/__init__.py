"""One reader per tool. To support another tool, write a reader and list it here."""

from __future__ import annotations

from .antigravity import Antigravity
from .base import Agent, Chat, Message
from .claude import Claude
from .codex import Codex
from .gemini import Gemini
from .opencode import OpenCode

AGENTS: dict[str, Agent] = {a.name: a for a in (Claude(), Codex(), OpenCode(), Antigravity(), Gemini())}

__all__ = ["AGENTS", "Agent", "Chat", "Message", "find", "list_chats"]


def list_chats(agent: str | None = None, query: str = "") -> list[Chat]:
    """Newest first. Every word of the query must be in the title or the folder."""
    words = query.lower().split()
    found = [c for name, a in AGENTS.items() if agent in (None, name) for c in a.chats()]
    found = [c for c in found if all(w in f"{c.title} {c.folder}".lower() for w in words)]
    return sorted(found, key=lambda c: c.updated, reverse=True)


def find(ref: str) -> Chat:
    """Look up "agent:id", or any unique start of an id."""
    agent, _, chat_id = ref.rpartition(":")
    if agent and agent not in AGENTS:
        raise LookupError(f"unknown tool '{agent}'; use one of: {', '.join(AGENTS)}")
    matches = [c for c in list_chats(agent or None) if chat_id and c.id.startswith(chat_id)]
    exact = [c for c in matches if c.id == chat_id]
    if len(exact or matches) != 1:
        problem = "matches more than one chat" if matches else "was not found"
        raise LookupError(f"'{ref}' {problem}; run 'chatportage list' to see the ids")
    return (exact or matches)[0]
