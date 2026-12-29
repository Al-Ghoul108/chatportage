"""Each reader, on a small file in that tool's real layout."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest
from conftest import write_lines

from chatportage.agents import AGENTS, find, list_chats


def only(agent):
    (chat,) = AGENTS[agent].chats()
    return chat, [(m.role, m.text, m.tools) for m in AGENTS[agent].messages(chat)]


def claude_chat(home, chat_id="c1", text="Fix login"):
    return write_lines(
        home / ".claude" / "projects" / "D--app" / f"{chat_id}.jsonl",
        {"type": "user", "cwd": "/app", "isMeta": True, "message": {"content": "caveat"}},
        {"type": "user", "cwd": "/app", "message": {"content": f"{text}<system-reminder>x</system-reminder>"}},
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "thinking", "thinking": "hmm"},
                    {"type": "text", "text": "Looking."},
                    {"type": "tool_use", "name": "Read"},
                ]
            },
        },
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "file body"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Fixed."}]}},
        {"type": "assistant", "isSidechain": True, "message": {"content": "subagent"}},
    )


def test_claude(fake_home):
    claude_chat(fake_home)
    chat, messages = only("claude")
    assert (chat.title, chat.folder) == ("Fix login", "/app")
    assert messages == [("user", "Fix login", []), ("assistant", "Looking.\n\nFixed.", ["Read"])]


def test_codex(fake_home):
    def item(**payload):
        return {"type": "response_item", "payload": payload}

    write_lines(
        fake_home / ".codex" / "sessions" / "2026" / "12" / "01" / "rollout-x.jsonl",
        {"type": "session_meta", "payload": {"id": "x1", "cwd": "/app"}},
        item(type="message", role="user", content=[{"type": "input_text", "text": "<environment_context>.."}]),
        item(type="message", role="user", content=[{"type": "input_text", "text": "Add tests"}]),
        item(type="function_call", name="shell"),
        item(type="message", role="assistant", content=[{"type": "output_text", "text": "Added."}]),
    )
    chat, messages = only("codex")
    assert (chat.id, chat.title, chat.folder) == ("x1", "Add tests", "/app")
    assert messages == [("user", "Add tests", []), ("assistant", "Added.", ["shell"])]


@pytest.mark.parametrize("layout", ["old", "new"])
def test_opencode(fake_home, layout):
    path = fake_home / ".local" / "share" / "opencode" / "opencode.db"
    path.parent.mkdir(parents=True)
    table = "session" if layout == "old" else "session_v2"
    with closing(sqlite3.connect(path)) as db:
        db.execute(f"CREATE TABLE {table} (id, title, directory, time_updated, parent_id)")
        db.execute(
            f"INSERT INTO {table} VALUES ('s1', 'Fix bug', '/app', 1700000000000, NULL), ('s2', 'sub', '/', 1, 's1')"
        )
        if layout == "old":
            db.execute("CREATE TABLE message (id, session_id, time_created, data)")
            db.execute("CREATE TABLE part (id, message_id, time_created, data)")
            for n, (role, part) in enumerate(
                [
                    ("user", {"type": "text", "text": "Why?"}),
                    ("assistant", {"type": "tool", "tool": "bash"}),
                    ("assistant", {"type": "text", "text": "Because."}),
                ]
            ):
                db.execute("INSERT INTO message VALUES (?, 's1', ?, ?)", (n, n, json.dumps({"role": role})))
                db.execute("INSERT INTO part VALUES (?, ?, ?, ?)", (n, n, n, json.dumps(part)))
        else:
            db.execute("CREATE TABLE session_message (id, session_id, type, seq, data)")
            db.execute("CREATE TABLE session_part (message_id, session_id, ordinal, data)")
            db.execute("INSERT INTO session_message VALUES ('m1','s1','user',1,?)", (json.dumps({"text": "Why?"}),))
            db.execute("INSERT INTO session_message VALUES ('m2','s1','assistant',2,'{\"content\": []}')")
            db.execute(
                "INSERT INTO session_part VALUES ('m2','s1',0,?)", (json.dumps({"type": "tool", "name": "bash"}),)
            )
            db.execute(
                "INSERT INTO session_part VALUES ('m2','s1',1,?)", (json.dumps({"type": "text", "text": "Because."}),)
            )
        db.commit()
    chat, messages = only("opencode")
    assert (chat.id, chat.title, chat.folder) == ("s1", "Fix bug", "/app")
    assert messages == [("user", "Why?", []), ("assistant", "Because.", ["bash"])]


def test_antigravity(fake_home):
    root = fake_home / ".gemini" / "antigravity"
    write_lines(
        root / "brain" / "g1" / ".system_generated" / "logs" / "transcript_full.jsonl",
        {"type": "USER_INPUT", "content": "<USER_REQUEST>\nBuild it\n</USER_REQUEST><EXTRA_DATA>t</EXTRA_DATA>"},
        {"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "view_file"}]},
        {"type": "GENERIC", "content": "tool output"},
        {"type": "PLANNER_RESPONSE", "content": "Built."},
    )
    with closing(sqlite3.connect(root / "conversation_summaries.db")) as db:
        db.execute("CREATE TABLE conversation_summaries (conversation_id, title, workspace_uris)")
        db.execute("INSERT INTO conversation_summaries VALUES ('g1', 'Builder', '[\"file:///d%3A/My%20App\"]')")
        db.commit()
    chat, messages = only("antigravity")
    assert (chat.title, chat.folder) == ("Builder", "d:/My App")
    assert messages == [("user", "Build it", []), ("assistant", "Built.", ["view_file"])]


def test_gemini(fake_home):
    write_lines(
        fake_home / ".gemini" / "tmp" / "app" / "chats" / "session-1.jsonl",
        {"sessionId": "e1", "kind": "main"},
        {"id": "1", "type": "user", "content": [{"text": "Hello"}]},
        {"$set": {"lastUpdated": "now"}},
        {"id": "2", "type": "gemini", "content": "Hi", "toolCalls": [{"name": "ls"}]},
        {"id": "2", "type": "gemini", "content": "Hi there", "toolCalls": [{"name": "ls"}]},
    )
    chat, messages = only("gemini")
    assert chat.id == "e1"
    assert messages == [("user", "Hello", []), ("assistant", "Hi there", ["ls"])]


def test_listing_and_finding(fake_home):
    claude_chat(fake_home, "abc1", "Fix login page")
    claude_chat(fake_home, "abd2", "Write docs")
    assert [c.id for c in list_chats(query="LOGIN fix")] == ["abc1"]
    assert find("claude:abc").id == "abc1"
    assert find("abd2").id == "abd2"
    for bad in ("ab", "nope", "", "word:abc1"):
        with pytest.raises(LookupError):
            find(bad)


def test_nothing_installed():
    assert list_chats() == []
