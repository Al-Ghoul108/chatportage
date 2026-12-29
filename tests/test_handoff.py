from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from test_agents import claude_chat

from chatportage import cli, handoff
from chatportage.agents import AGENTS, Chat, Message, find

CHAT = Chat("opencode", "s1234567890", "Fix: the/bug?", "/app", datetime(2026, 12, 1, tzinfo=timezone.utc), Path("x"))


@pytest.mark.parametrize(
    "secret",
    [
        "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
        "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
        "AIzaSyA1234567890abcdefghijklmnopqrstuv",
        "AKIAABCDEFGHIJKLMNOP",
        "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----",
    ],
)
def test_keys_are_hidden(secret):
    text, count = handoff.redact(f"use {secret} please")
    assert (text, count) == ("use [removed secret] please", 1)


def test_passwords_are_hidden_but_prose_is_not():
    text, count = handoff.redact('DB_PASSWORD="hunter2hunter2" and postgres://me:hunter2@host/db')
    assert "hunter2" not in text and count == 2 and "@host/db" in text
    prose = "The password field is broken and the token count is 512."
    assert handoff.redact(prose) == (prose, 0)


def test_quoted_passwords_with_spaces_and_bearer_tokens_are_hidden():
    text, count = handoff.redact('password: "my long secret", Authorization: Bearer abcdefghij0123456789')
    assert (text, count) == ("password: [removed secret], Authorization: Bearer [removed secret]", 2)


def test_long_chats_keep_the_opening_and_the_latest():
    messages = [Message("user", "goal")] + [Message("assistant", f"{n}" * 10) for n in range(1, 9)]
    kept, skipped = handoff.trim(messages, 34)
    assert [m.text[:4] for m in kept] == ["goal", "6666", "7777", "8888"]
    assert skipped == 5


def test_a_huge_last_message_is_still_carried():
    kept, skipped = handoff.trim([Message("user", "a"), Message("assistant", "b" * 100)], 10)
    assert len(kept) == 2 and skipped == 0


def test_markdown(tmp_path):
    messages = [Message("user", "Why?"), Message("assistant", "Because.", ["bash", "bash", "read"])]
    text = handoff.to_markdown(CHAT, messages, 3)
    assert "started in **opencode**" in text and "3 earlier messages left out" in text
    assert "*Tools used: bash ×2, read*" in text
    path = handoff.save(CHAT, text, tmp_path)
    assert path.name == "Fix-the-bug-s1234567.md" and path.read_text(encoding="utf-8") == text


def test_a_chat_moved_to_claude_reads_back_the_same(fake_home, tmp_path):
    messages = [Message("user", "سؤال"), Message("user", "more"), Message("assistant", "جواب")]
    session = AGENTS["claude"].create(handoff.for_claude(messages, CHAT), str(tmp_path), "Moved")
    chat = find(session)
    got = AGENTS["claude"].messages(chat)
    assert (chat.folder, chat.title) == (str(tmp_path), "Moved")
    assert [m.role for m in got] == ["user", "assistant"]
    assert got[0].text.endswith("سؤال\n\nmore") and got[1].text == "جواب"
    lines = [json.loads(s) for s in chat.source.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["parentUuid"] is None and lines[1]["parentUuid"] == lines[0]["uuid"]


def test_move_command(fake_home, tmp_path, capsys):
    claude_chat(fake_home, "abc1", "Deploy with ghp_abcdefghijklmnopqrstuvwxyz0123456789")
    assert cli.main(["move", "claude:abc1", "--to", "antigravity", "--output", str(tmp_path / "out")]) == 0
    (saved,) = (tmp_path / "out").iterdir()
    assert "ghp_" not in saved.read_text(encoding="utf-8")
    assert "1 secrets hidden" in capsys.readouterr().out


def test_problems_are_reported_without_a_traceback(capsys):
    assert cli.main(["move", "claude:nope", "--to", "codex"]) == 1
    assert cli.main(["accounts", "status"]) == 1
    assert cli.main(["codex-projects"]) == 1
    assert capsys.readouterr().err.count("chatportage: ") == 3
