from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def fake_home(tmp_path, monkeypatch) -> Path:
    """No test may touch the real home folder."""
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "CHATPORTAGE_CLAUDE_DATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CHATPORTAGE_HOME_OVERRIDE", str(tmp_path / "home"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "home" / "local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "home" / "roaming"))
    monkeypatch.setenv("CHATPORTAGE_STATE", str(tmp_path / "state"))
    (tmp_path / "home").mkdir()
    return tmp_path / "home"


def write_lines(path: Path, *lines: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    return path
