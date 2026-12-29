"""Account switching, played out on throwaway folders."""

from __future__ import annotations

import json

import pytest

from chatportage.accounts.store import Store
from chatportage.accounts.sync import NotReady, Syncer
from chatportage.files import Log
from chatportage.paths import deep


def uid(n: int) -> str:
    return f"{n:08x}-0000-0000-0000-000000000000"


A, B, C = (f"{uid(n)}/{uid(n + 1)}" for n in (1, 3, 5))


class World:
    def __init__(self, tmp_path):
        self.data, self.state, self.logs = deep(tmp_path / "claude"), tmp_path / "state", []
        self.running = True
        for key in (A, B):
            self.folder(key).mkdir(parents=True)
        self.restart()

    def restart(self):
        store = Store(self.data)
        store.app_running = lambda: self.running
        self.sync = Syncer(store, self.state, self.logs.append)
        self.sync.PROGRESS_EVERY = 0

    def folder(self, key):
        return self.data / "claude-code-sessions" / key

    def path(self, key, n):
        return self.folder(key) / f"local_{uid(n)}.json"

    def sign_in(self, key):
        account, org = key.split("/")
        config = {"lastKnownAccountUuid": account, "lastActiveOrgUuid": org}
        (self.data / "config.json").write_text(json.dumps(config), encoding="utf-8")

    def put(self, key, n, **changes):
        record = self.get(key, n) or {
            "sessionId": f"local_{uid(n)}",
            "cliSessionId": uid(n),
            "title": f"chat {n}",
            "lastActivityAt": 1,
        }
        self.path(key, n).write_text(json.dumps({**record, **changes}), encoding="utf-8")

    def get(self, key, n):
        path = self.path(key, n)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    w.sign_in(A)
    w.put(A, 10)
    w.put(B, 10)
    w.sync.run()
    return w


def test_first_run_takes_pins_from_the_signed_in_account(tmp_path):
    w = World(tmp_path)
    w.sign_in(A)
    w.put(A, 10, isStarred=False)
    w.put(B, 10, isStarred=True)
    w.sync.run()
    assert w.get(B, 10)["isStarred"] is False


def test_first_run_makes_a_backup(world):
    copy = deep(world.state / "backup-before-first-sync" / B / f"local_{uid(10)}.json")
    assert json.loads(copy.read_text(encoding="utf-8"))["title"] == "chat 10"


def test_first_run_needs_a_signed_in_account(tmp_path):
    w = World(tmp_path)
    w.put(A, 10)
    with pytest.raises(NotReady):
        w.sync.run()


def test_pin_name_archive_and_progress_reach_the_other_account(world):
    world.put(A, 10, isStarred=True, title="اسم جديد", titleSource="user", isArchived=True, lastActivityAt=9)
    world.sync.run()
    got = world.get(B, 10)
    assert (got["isStarred"], got["title"], got["isArchived"], got["lastActivityAt"]) == (True, "اسم جديد", True, 9)


def test_changes_flow_back_after_switching(world):
    world.put(A, 10, isStarred=True)
    world.sync.run()
    world.sign_in(B)
    world.put(B, 10, isStarred=False)
    world.sync.run()
    assert world.get(A, 10)["isStarred"] is False


def test_rewriting_a_file_without_changing_it_wins_nothing(world):
    """The case where "newest file wins" brings an old pin back."""
    world.put(A, 10, isStarred=True)
    world.sync.run()
    world.sign_in(B)
    world.put(A, 10)
    world.put(B, 10, isStarred=False)
    world.put(A, 10)  # touched last, same content
    world.sync.run()
    assert world.get(A, 10)["isStarred"] is False


def test_different_properties_changed_on_two_accounts_both_survive(world):
    world.running = False
    world.put(A, 10, title="renamed on A")
    world.put(B, 10, isStarred=True)
    world.sync.run()
    for key in (A, B):
        assert (world.get(key, 10)["title"], world.get(key, 10)["isStarred"]) == ("renamed on A", True)


def test_a_fork_arrives_with_its_parent_but_without_permissions(world):
    world.put(
        A,
        11,
        forkedFromSessionId=f"local_{uid(10)}",
        spawnedFrom={"userFork": True},
        sessionPermissionUpdates=["allow everything"],
        remoteMcpServersConfig=["mail"],
        permissionMode="bypassPermissions",
    )
    world.sync.run()
    got = world.get(B, 11)
    assert got["forkedFromSessionId"] == f"local_{uid(10)}"
    assert got["permissionMode"] == "acceptEdits"
    assert not {"sessionPermissionUpdates", "remoteMcpServersConfig"} & got.keys()


def test_an_account_keeps_its_own_connectors(world):
    world.put(B, 10, remoteMcpServersConfig=["calendar"])
    world.put(A, 10, title="new", remoteMcpServersConfig=["mail"])
    world.sync.run()
    assert world.get(B, 10)["remoteMcpServersConfig"] == ["calendar"]


def test_the_signed_in_list_waits_until_the_app_is_closed(world):
    world.put(B, 10, title="changed elsewhere")
    world.sync.run()
    assert world.get(A, 10)["title"] == "chat 10"
    world.running = False
    world.sync.run()
    assert world.get(A, 10)["title"] == "changed elsewhere"


def test_a_deleted_chat_does_not_come_back(world):
    world.path(A, 10).unlink()
    (world.folder(A) / f"deleted_{uid(10)}").touch()
    world.running = False
    world.sync.run()
    assert world.get(A, 10) is None
    assert world.get(B, 10) is not None  # and nothing is deleted for you


def test_chats_without_a_conversation_yet_are_not_taken_for_duplicates(world):
    world.put(A, 11, cliSessionId=None)
    world.put(A, 12, cliSessionId=None)
    world.sync.run()
    assert world.get(B, 11) and world.get(B, 12)


def test_the_same_conversation_is_not_listed_twice(world):
    world.put(A, 11, cliSessionId=uid(10))
    world.sync.run()
    assert world.get(B, 11) is None


def test_a_new_account_gets_every_chat(world):
    world.folder(C).mkdir(parents=True)
    world.put(C, 12)
    world.sync.run()
    assert world.get(C, 10) and world.get(B, 12)


def test_memory_survives_a_restart(world):
    world.restart()
    world.put(A, 10, title="after restart")
    world.sync.run()
    assert world.get(B, 10)["title"] == "after restart"


def test_nothing_is_written_when_nothing_changed(world):
    before = {p: p.stat().st_mtime_ns for p in world.data.rglob("*.json")}
    assert not world.sync.run()
    assert before == {p: p.stat().st_mtime_ns for p in world.data.rglob("*.json")}


def test_a_log_that_cannot_be_written_does_not_stop_the_sync(tmp_path):
    Log(tmp_path)("the path is a folder, so writing fails")


def test_dry_run_writes_nothing(tmp_path):
    w = World(tmp_path)
    w.sign_in(A)
    w.put(A, 10, isStarred=True)
    w.put(B, 10)
    w.sync.dry_run = True
    assert w.sync.run()["pin"] == 1
    assert "isStarred" not in w.get(B, 10)
    assert not w.state.exists()


def test_a_broken_file_is_skipped_and_kept(world):
    world.path(B, 13).write_text("{ half", encoding="utf-8")
    world.put(A, 10, title="still works")
    world.sync.run()
    assert world.get(B, 10)["title"] == "still works"
    assert world.path(B, 13).read_text(encoding="utf-8") == "{ half"
