"""Reads and writes Claude Desktop's per-account session lists.

Layout: <data>/claude-code-sessions/<account>/<organization>/local_<id>.json
A deleted chat leaves a marker named deleted_<id> in the same folder.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..files import read_json, write_json
from ..paths import deep

Record = dict[str, Any]
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


@dataclass
class Snapshot:
    """What is on disk right now. Lists are keyed "<account>/<organization>"."""

    lists: dict[str, dict[str, Record]] = field(default_factory=dict)
    deleted: set[str] = field(default_factory=set)


class Store:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.root = deep(data_dir / "claude-code-sessions")
        self._cache: dict[str, tuple[int, Record]] = {}

    def _folders(self) -> list[tuple[str, Path]]:
        found = []
        for account in self.root.iterdir():
            if not UUID.fullmatch(account.name) or account.is_symlink():
                continue
            for org in account.iterdir():
                if UUID.fullmatch(org.name) and org.is_dir() and not org.is_symlink():
                    found.append((f"{account.name}/{org.name}", org))
        return found

    def read(self) -> Snapshot:
        snap = Snapshot()
        for key, folder in self._folders():
            records: dict[str, Record] = {}
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.startswith("deleted_"):
                        snap.deleted.add("local_" + entry.name[len("deleted_") :])
                    elif entry.name.startswith("local_") and entry.name.endswith(".json"):
                        record = self._load(entry)
                        if record is not None:
                            records[entry.name[: -len(".json")]] = record
            if records:  # accounts also get empty folders for organizations they never used
                snap.lists[key] = records
        return snap

    def _load(self, entry: os.DirEntry[str]) -> Record | None:
        try:
            modified = entry.stat().st_mtime_ns
            hit = self._cache.get(entry.path)
            if hit is None or hit[0] != modified:
                record = read_json(Path(entry.path))
                if not isinstance(record, dict):
                    return None
                hit = self._cache[entry.path] = (modified, record)
            return hit[1]
        except (OSError, ValueError):  # half-written or locked: the next look gets it
            return None

    def write(self, key: str, chat_id: str, record: Record) -> None:
        path = self.root.joinpath(*key.split("/"), chat_id + ".json")
        write_json(path, record)
        self._cache.pop(str(path), None)

    def fingerprint(self) -> int:
        """Changes whenever any list changes. Much cheaper than read()."""
        seen: list[object] = [self.active()]
        for _, folder in self._folders():
            with os.scandir(folder) as entries:
                for e in entries:
                    if e.name.startswith(("local_", "deleted_")):
                        seen.append((e.path, e.stat().st_mtime_ns))
        return hash(tuple(seen))

    def active(self) -> str | None:
        """The list of the account signed in right now."""
        try:
            config = read_json(self.data_dir / "config.json")
        except (OSError, ValueError):
            return None
        account, org = config.get("lastKnownAccountUuid"), config.get("lastActiveOrgUuid")
        return f"{account}/{org}" if account and org else None

    @staticmethod
    def app_running() -> bool:
        """Errs towards True, which only means waiting before writing."""
        if sys.platform == "win32":
            command = ["tasklist", "/FI", "IMAGENAME eq claude.exe", "/FO", "CSV", "/NH"]
            flags = 0x08000000  # CREATE_NO_WINDOW
        else:
            command = ["ps", "-A", "-o", "comm="]
            flags = 0
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=15, creationflags=flags)
        except (OSError, subprocess.SubprocessError):
            return True
        return out.returncode != 0 or "claude" in out.stdout.lower()
