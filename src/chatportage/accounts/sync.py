"""Three-way merge of the session lists, one property at a time.

Copying whole files and letting the newest win has two problems. A file can be
rewritten without the user changing anything, so a stale pin or name can win. And
it carries one account's connectors and granted permissions into another.

Instead we remember what each list looked like last time. A property that differs
from that memory was changed by the user in that list, so that value becomes the
agreed one and is written to the other lists. Everything else is left alone.
"""

from __future__ import annotations

import shutil
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..files import read_json, write_json
from ..paths import deep
from .store import Record, Snapshot, Store

# property -> (fields that reveal a change, every field copied along with it)
PROPERTIES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "pin": (("isStarred",), ("isStarred",)),
    "archive": (("isArchived",), ("isArchived", "archiveSetAtMs", "autoArchiveExempt")),
    "name": (("title",), ("title", "titleSource", "titleSetAtMs", "previousTitles", "titleTurn")),
    "fork": (
        ("forkedFromSessionId", "spawnedFrom"),
        ("forkedFromSessionId", "forkedAtMessageUuid", "spawnedFrom"),
    ),
    "progress": (
        ("cliSessionId", "lastActivityAt"),
        (
            "cliSessionId",
            "priorCliSessionIds",
            "priorCliSessionLeftAt",
            "lastActivityAt",
            "lastAssistantUuid",
            "lastAssistantCliSessionId",
            "completedTurns",
            "latestUserFrameAt",
            "lastTurnEdgeAt",
            "postTurnSummary",
            "postTurnSummaryFor",
            "cwd",
            "originCwd",
            "worktreeName",
            "worktreePath",
            "branch",
            "sourceBranch",
            "prs",
        ),
    ),
}

# Belongs to one account, or is a permission granted there. Never copied.
PRIVATE_FIELDS = frozenset(
    {
        "bridgeSessionIds",
        "pinCopyId",
        "remoteControlAutoEligible",
        "remoteControlAwaitsSignIn",
        "remoteControlUserEnabled",
        "sendToProjectRemoteControlOffer",
        "connectorKeyHolders",
        "remoteMcpServersConfig",
        "toolSurfaceSnapshot",
        "servedConnectorCalls",
        "envScopeId",
        "startedFromEnvironmentId",
        "sessionPermissionUpdates",
        "alwaysAllowedReasons",
        "bypassChosenInApp",
        "queuedSideSessionNotes",
        "pendingSystemReminder",
        "error",
        "errorAt",
        "errorRows",
        "scheduledTaskId",
    }
)

Marks = dict[str, list[Any]]


class NotReady(RuntimeError):
    pass


def mark(record: Record, prop: str) -> list[Any]:
    """The value used to notice a change. A missing flag means the same as false."""
    values = [record.get(name) for name in PROPERTIES[prop][0]]
    return [bool(v) for v in values] if prop in ("pin", "archive") else values


def marks(record: Record) -> Marks:
    return {prop: mark(record, prop) for prop in PROPERTIES}


def take(record: Record, prop: str) -> Record:
    return {name: record[name] for name in PROPERTIES[prop][1] if name in record}


def activity(record: Record) -> float:
    return record.get("lastActivityAt") or 0


class Syncer:
    PROGRESS_EVERY = 20.0  # seconds between progress copies of one busy chat

    def __init__(self, store: Store, state_dir: Path, log: Callable[[str], None], dry_run: bool = False):
        self.store, self.state_dir, self.log, self.dry_run = store, state_dir, log, dry_run
        self.state_file = state_dir / "accounts.json"
        self.seen: dict[str, dict[str, Marks]] = {}
        self.agreed: dict[str, dict[str, Record]] = {}
        self._progress_sent: dict[tuple[str, str], float] = {}
        if self.state_file.exists():
            saved = read_json(self.state_file)
            self.seen, self.agreed = saved["seen"], saved["agreed"]

    @property
    def first_run(self) -> bool:
        return not self.agreed

    def run(self) -> Counter[str]:
        """One pass. Returns how many of each change were written."""
        snap, active = self.store.read(), self.store.active()
        if self.first_run:
            if active not in snap.lists:
                raise NotReady("Open the Code tab once on the signed-in account, then try again.")
            if not self.dry_run:
                self._back_up()
        dirty = self._learn(snap, active)
        written = self._apply(snap, active)
        if (dirty or written) and not self.dry_run:
            write_json(self.state_file, {"seen": self.seen, "agreed": self.agreed})
        return written

    def _back_up(self) -> None:
        target = deep(self.state_dir / "backup-before-first-sync")
        if not target.exists():
            partial = target.with_name(target.name + ".partial")
            shutil.rmtree(partial, ignore_errors=True)
            shutil.copytree(self.store.root, partial)
            partial.rename(target)
            self.log(f"backup saved to {self.state_dir / target.name}")

    def _learn(self, snap: Snapshot, active: str | None) -> bool:
        """Work out what the user changed since the last pass."""
        dirty = False
        # The signed-in list goes last, so its change wins if two lists changed at once.
        order = sorted(snap.lists, key=lambda key: key == active)
        for chat in {c for records in snap.lists.values() for c in records}:
            holders = [key for key in order if chat in snap.lists[key]]
            if chat not in self.agreed:
                self._first_sight(chat, [snap.lists[k][chat] for k in holders], holders[-1] == active)
                for key in holders:
                    self.seen.setdefault(key, {})[chat] = marks(snap.lists[key][chat])
                dirty = True
                continue
            for key in holders:
                record = snap.lists[key][chat]
                known = self.seen.setdefault(key, {}).get(chat)
                now = marks(record)
                if known == now:
                    continue
                for prop in PROPERTIES:
                    if known and known.get(prop) != now[prop]:
                        self._accept(chat, prop, record)
                self.seen[key][chat] = now
                dirty = True
        return dirty

    def _first_sight(self, chat: str, copies: list[Record], active_holds_it: bool) -> None:
        source = copies[-1] if active_holds_it else max(copies, key=activity)
        self.agreed[chat] = {prop: take(source, prop) for prop in PROPERTIES}
        same_chat = [c for c in copies if c.get("cliSessionId") == source.get("cliSessionId")]
        self.agreed[chat]["progress"] = take(max(same_chat, key=activity), "progress")

    def _accept(self, chat: str, prop: str, record: Record) -> None:
        agreed = self.agreed[chat]
        if prop == "fork" and not any(mark(record, prop)):
            return  # a chat never stops being a fork; the field was only dropped
        if prop == "progress" and activity(record) < activity(agreed[prop]):
            return
        if mark(agreed[prop], prop) != mark(record, prop):
            agreed[prop] = take(record, prop)

    def _apply(self, snap: Snapshot, active: str | None) -> Counter[str]:
        """Write the agreed values into every list that differs."""
        written: Counter[str] = Counter()
        present = {c for records in snap.lists.values() for c in records}
        for key, records in snap.lists.items():
            # The app keeps the signed-in list in memory and would overwrite our change.
            if key == active and self.store.app_running():
                continue
            conversations = {r.get("cliSessionId") for r in records.values()}
            for chat in present:
                if self.store.active() != active:
                    return written  # the user is switching accounts; start over next pass
                record, changes = self._merged(snap, key, chat, conversations)
                if not changes:
                    continue
                if not self.dry_run:
                    try:
                        self.store.write(key, chat, record)
                    except OSError as error:
                        self.log(f"could not write {chat} for {key[:8]}: {error}")
                        continue
                conversations.add(record.get("cliSessionId"))
                self.seen.setdefault(key, {})[chat] = marks(record)
                written.update(changes)
                if changes != ["progress"]:
                    self.log(f"{key[:8]} <- {', '.join(changes)}: {record.get('title')}")
        return written

    def _merged(self, snap: Snapshot, key: str, chat: str, conversations: set[Any]) -> tuple[Record, list[str]]:
        agreed = self.agreed[chat]
        current = snap.lists[key].get(chat)
        if current is None:
            chosen = agreed["pin"].get("isStarred") or agreed["name"].get("titleSource") == "user"
            conversation = agreed["progress"].get("cliSessionId")
            listed = conversation is not None and conversation in conversations
            if chat in snap.deleted or (listed and not chosen):
                return {}, []
            source = next(r[chat] for r in snap.lists.values() if chat in r)
            record = {k: v for k, v in source.items() if k not in PRIVATE_FIELDS}
            if record.get("permissionMode") == "bypassPermissions":
                record["permissionMode"] = "acceptEdits"
            for prop in PROPERTIES:
                self._put(record, prop, agreed[prop])
            return record, ["new chat"]
        record, changes = dict(current), []
        for prop in PROPERTIES:
            if mark(record, prop) == mark(agreed[prop], prop):
                continue
            if prop == "progress":
                now = time.monotonic()
                if now - self._progress_sent.get((key, chat), float("-inf")) < self.PROGRESS_EVERY:
                    continue
                self._progress_sent[key, chat] = now
            self._put(record, prop, agreed[prop])
            changes.append(prop)
        return record, changes

    @staticmethod
    def _put(record: Record, prop: str, values: Record) -> None:
        for name in PROPERTIES[prop][1]:
            record.pop(name, None)
        record.update(values)


def watch(syncer: Syncer, tick: float = 3.0) -> None:
    """Keep the lists the same until the process is stopped."""
    last_seen, last_run, last_error = None, float("-inf"), ""
    while True:
        try:
            now = syncer.store.fingerprint()
            if now != last_seen or time.monotonic() - last_run >= syncer.PROGRESS_EVERY:
                syncer.run()
                last_seen, last_run, last_error = now, time.monotonic(), ""
        except Exception as error:  # a background job must outlive one bad read
            if repr(error) != last_error:
                last_error = repr(error)
                syncer.log(f"error: {last_error}")
        time.sleep(tick)
