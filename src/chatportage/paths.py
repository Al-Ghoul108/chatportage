"""Where each app keeps its data on Windows, macOS and Linux."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("CHATPORTAGE_HOME_OVERRIDE") or Path.home())


def deep(path: Path) -> Path:
    """Lets Windows open paths longer than 260 characters, which these tools do create."""
    if sys.platform == "win32" and not str(path).startswith("\\\\"):
        return Path("\\\\?\\" + str(path.absolute()))
    return path


def state_dir() -> Path:
    """chatportage's own folder: state, log, backup and handoff files."""
    return Path(os.environ.get("CHATPORTAGE_STATE") or home() / ".chatportage")


def claude_data_dirs() -> list[Path]:
    """Candidate Claude Desktop data folders, most likely first."""
    override = os.environ.get("CHATPORTAGE_CLAUDE_DATA")
    if override:
        return [Path(override)]
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA") or home() / "AppData" / "Local")
        roaming = Path(os.environ.get("APPDATA") or home() / "AppData" / "Roaming")
        return [*sorted((local / "Claude-Data").glob("claude_*")), roaming / "Claude"]
    if sys.platform == "darwin":
        return [home() / "Library" / "Application Support" / "Claude"]
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home() / ".config")
    return [config / "Claude"]


def claude_data_dir() -> Path | None:
    """The folder that really holds session lists, or None."""
    found = [d for d in claude_data_dirs() if (d / "claude-code-sessions").is_dir()]
    return max(found, key=lambda d: (d / "claude-code-sessions").stat().st_mtime, default=None)
