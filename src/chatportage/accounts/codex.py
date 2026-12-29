"""Bring Codex projects back after switching ChatGPT accounts. Experimental.

The Codex desktop app moves the local project list of the account you leave into
electron-account-renderer-state-v1.inactive, and the next account starts empty
(openai/codex#60364). This copies what is missing back to the signed-in account.
It only fills gaps: an existing value is never replaced.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from ..files import read_json, write_json
from ..paths import home

ARCHIVE = "electron-account-renderer-state-v1"
FIELDS = (
    "local-projects",
    "project-order",
    "thread-project-assignments",
    "projectless-thread-ids",
    "thread-workspace-root-hints",
    "thread-project-membership-host-ids",
)


def state_file() -> Path:
    return home() / ".codex" / ".codex-global-state.json"


def fill_gaps(state: dict[str, Any]) -> dict[str, int]:
    """Merge every inactive account's local projects into the live ones, in place."""
    added: dict[str, int] = {}
    archive = state.get(ARCHIVE)
    inactive = archive.get("inactive") if isinstance(archive, dict) else None
    for snapshot in (inactive or {}).values():
        saved = snapshot.get("globals", snapshot) if isinstance(snapshot, dict) else {}
        for name in FIELDS:
            old, live = saved.get(name), state.get(name)
            if not old:
                continue
            if isinstance(old, dict) and isinstance(live, (dict, type(None))):
                missing = {k: v for k, v in old.items() if k not in (live or {})}
                state[name], count = {**(live or {}), **missing}, len(missing)
            elif isinstance(old, list) and isinstance(live, (list, type(None))):
                new = [v for v in old if v not in (live or [])]
                state[name], count = [*(live or []), *new], len(new)
            else:
                continue  # a shape we don't know: leave it alone
            if count:
                added[name] = added.get(name, 0) + count
    return added


def restore(apply: bool) -> tuple[dict[str, int], Path | None]:
    path = state_file()
    state = read_json(path)
    added = fill_gaps(state)
    if not apply or not added:
        return added, None
    backup = path.with_name(f"{path.name}.chatportage-{time.strftime('%Y%m%d-%H%M%S')}.bak")
    shutil.copy2(path, backup)
    write_json(path, state)
    return added, backup
