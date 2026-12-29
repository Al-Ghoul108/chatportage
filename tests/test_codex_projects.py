from __future__ import annotations

import json

from chatportage.accounts import codex


def state():
    old = {
        "local-projects": {"p1": {"name": "old"}, "p2": {"name": "gone"}},
        "project-order": ["p1", "p2"],
        "thread-project-assignments": {"t1": "p2"},
        "secret-setting": 1,
    }
    return {
        "local-projects": {"p1": {"name": "mine"}},
        "project-order": ["p1"],
        codex.ARCHIVE: {"inactive": {"hash": {"globals": old}}},
    }


def write(home):
    path = home / ".codex" / ".codex-global-state.json"
    path.parent.mkdir()
    path.write_text(json.dumps(state()), encoding="utf-8")
    return path


def test_gaps_are_filled_and_existing_values_kept(fake_home):
    path = write(fake_home)
    added, backup = codex.restore(apply=True)
    got = json.loads(path.read_text(encoding="utf-8"))
    assert added == {"local-projects": 1, "project-order": 1, "thread-project-assignments": 1}
    assert got["local-projects"] == {"p1": {"name": "mine"}, "p2": {"name": "gone"}}
    assert got["project-order"] == ["p1", "p2"] and "secret-setting" not in got
    assert json.loads(backup.read_text(encoding="utf-8")) == state()


def test_preview_writes_nothing(fake_home):
    path = write(fake_home)
    added, backup = codex.restore(apply=False)
    assert added and backup is None and json.loads(path.read_text(encoding="utf-8")) == state()


def test_unknown_shapes_are_left_alone():
    odd = {"local-projects": ["x"], codex.ARCHIVE: {"inactive": {"h": {"globals": {"local-projects": {"p": 1}}}}}}
    assert codex.fill_gaps(odd) == {} and odd["local-projects"] == ["x"]
    assert codex.fill_gaps({}) == {}
