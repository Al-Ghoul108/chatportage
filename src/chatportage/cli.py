"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, handoff, paths
from .accounts import codex, service
from .accounts.store import Store
from .accounts.sync import NotReady, Syncer, watch
from .agents import AGENTS, find, list_chats
from .agents.claude import Claude
from .files import AlreadyRunning, Lock, Log


class Problem(Exception):
    """An error the user can act on; shown without a traceback."""


def _store() -> Store:
    data = paths.claude_data_dir()
    if data is None:
        raise Problem(
            "Claude Desktop's chat list was not found. Open its Code tab once, or set CHATPORTAGE_CLAUDE_DATA."
        )
    return Store(data)


def accounts_status(_: argparse.Namespace) -> None:
    store = _store()
    snap, active = store.read(), store.active()
    print(f"Data folder: {store.data_dir}")
    for key, records in sorted(snap.lists.items()):
        pinned = sum(bool(r.get("isStarred")) for r in records.values())
        print(f"  {key[:8]}  {len(records):>5} chats  {pinned:>3} pinned{'  (signed in)' if key == active else ''}")
    counts = Syncer(store, paths.state_dir(), lambda _: None, dry_run=True).run()
    print("Would change: " + (_describe(counts) or "nothing"))


def _describe(counts: dict[str, int]) -> str:
    return ", ".join(f"{name} ×{n}" for name, n in sorted(counts.items()))


def accounts_sync(args: argparse.Namespace) -> None:
    state = paths.state_dir()
    with Lock(state / "accounts.lock"):
        syncer = Syncer(_store(), state, Log(None if args.dry_run else state / "accounts.log"), args.dry_run)
        counts = syncer.run()
    print(("Would change: " if args.dry_run else "Changed: ") + (_describe(counts) or "nothing"))


def accounts_watch(_: argparse.Namespace) -> None:
    state = paths.state_dir()
    with Lock(state / "accounts.lock"):
        log = Log(state / "accounts.log")
        log("watching")
        watch(Syncer(_store(), state, log))


def accounts_install(_: argparse.Namespace) -> None:
    _store()  # fail now rather than in the background
    print(f"Installed: {service.install()}")
    print(f"Log: {paths.state_dir() / 'accounts.log'}")


def accounts_uninstall(_: argparse.Namespace) -> None:
    service.uninstall()
    print("Background sync removed. Your chats were not touched.")


def codex_projects(args: argparse.Namespace) -> None:
    if not codex.state_file().exists():
        raise Problem(f"Codex desktop state was not found at {codex.state_file()}")
    added, backup = codex.restore(args.apply)
    print(("Restored: " if args.apply else "Can restore: ") + (_describe(added) or "nothing is missing"))
    if backup:
        print(f"Backup: {backup}")
    elif added:
        print("Quit ChatGPT/Codex completely, then run this again with --apply.")


def list_command(args: argparse.Namespace) -> None:
    chats = list_chats(args.agent, args.query)
    for chat in chats[: args.limit]:
        print(f"{chat.updated.astimezone():%Y-%m-%d %H:%M}  {chat.ref}\n    {chat.title}  [{chat.folder or '-'}]")
    if len(chats) > args.limit:
        print(f"... and {len(chats) - args.limit} more; use --limit or add words to narrow it down")
    if not chats:
        print("No chats found.")


def move(args: argparse.Namespace) -> None:
    chat = find(args.chat)
    everything = AGENTS[chat.agent].messages(chat)
    messages, skipped, hidden = handoff.prepare(everything, args.max_chars, args.keep_secrets)
    if not messages:
        raise Problem("That chat has no readable messages.")
    if not args.keep_secrets:  # a title is often the first message, so it can hold one too
        chat.title = handoff.redact(chat.title)[0]
    print(f"{chat.title}\n  {len(messages)} messages carried, {skipped} left out, {hidden} secrets hidden")
    if args.to == "claude":
        folder = str(Path(args.folder or chat.folder or ".").resolve())
        if not Path(folder).is_dir():
            raise Problem(f"The project folder {folder} does not exist here; pass --folder.")
        session = Claude().create(handoff.for_claude(messages, chat), folder, chat.title)
        print(f'\nIn a terminal:\n  cd "{folder}"\n  claude --resume {session}')
        print(f"\nOr open this link for the desktop app:\n  claude://resume?session={session}")
        return
    path = handoff.save(
        chat,
        handoff.to_markdown(chat, messages, skipped),
        Path(args.output) if args.output else paths.state_dir() / "handoffs",
    )
    print(f"\nSaved: {path}")
    print(f"Paste this into {args.to}:\n\n  Read {path} and continue that conversation from where it stopped.")
    print("\nIf the tool cannot open files on this computer, attach the file instead.")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="chatportage", description="Keep AI coding chats with you when you change accounts or tools."
    )
    root.add_argument("--version", action="version", version=f"chatportage {__version__}")
    commands = root.add_subparsers(dest="command", required=True)

    accounts = commands.add_parser("accounts", help="same Claude Desktop chat list on all your accounts")
    actions = accounts.add_subparsers(dest="action", required=True)
    actions.add_parser("status", help="show each account and what a sync would change").set_defaults(
        run=accounts_status
    )
    sync = actions.add_parser("sync", help="sync once")
    sync.add_argument("--dry-run", action="store_true", help="show changes without writing")
    sync.set_defaults(run=accounts_sync)
    actions.add_parser("watch", help="keep syncing until stopped").set_defaults(run=accounts_watch)
    actions.add_parser("install", help="sync in the background from login").set_defaults(run=accounts_install)
    actions.add_parser("uninstall", help="remove the background sync").set_defaults(run=accounts_uninstall)

    projects = commands.add_parser(
        "codex-projects", help="restore Codex projects after an account switch (experimental)"
    )
    projects.add_argument("--apply", action="store_true", help="write the change; quit ChatGPT/Codex first")
    projects.set_defaults(run=codex_projects)

    listing = commands.add_parser("list", help="list chats from every tool")
    listing.add_argument("query", nargs="?", default="", help="words in the title or folder")
    listing.add_argument("--agent", choices=AGENTS)
    listing.add_argument("--limit", type=int, default=20)
    listing.set_defaults(run=list_command)

    mover = commands.add_parser("move", help="continue a chat in another tool")
    mover.add_argument("chat", help="agent:id from 'chatportage list'")
    mover.add_argument(
        "--to", required=True, metavar="TOOL", help="claude for a native session; any other name for a handoff file"
    )
    mover.add_argument("--folder", help="project folder for the new Claude session")
    mover.add_argument("--output", help="folder for the handoff file")
    mover.add_argument("--max-chars", type=int, default=handoff.DEFAULT_LIMIT)
    mover.add_argument("--keep-secrets", action="store_true", help="do not hide keys and passwords")
    mover.set_defaults(run=move)
    return root


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):  # chat titles can be in any language
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except (Problem, NotReady, AlreadyRunning, LookupError, OSError) as error:
        print(f"chatportage: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
