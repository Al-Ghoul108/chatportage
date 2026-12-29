# How it works

## The problem

Claude Desktop stores each account's Code-tab list here:

```
<data>/claude-code-sessions/<account>/<organization>/local_<id>.json
```

Each file holds a chat's title, pin, archive flag, fork parent and the id of the conversation it opens. The conversation itself is in `~/.claude/projects`, shared by all accounts. After a switch the app reads another folder, so the list changes while the conversations stay on disk.

`<data>` is `%LOCALAPPDATA%\Claude-Data\claude_*` or `%APPDATA%\Claude` on Windows, `~/Library/Application Support/Claude` on macOS and `~/.config/Claude` on Linux.

Pointing every account at one folder with a link does not work: the app refuses links when it saves.

## The merge

`accounts.json` in `~/.chatportage` holds two things:

- **seen**: what each list looked like after the last pass
- **agreed**: the current value of every property of every chat

Each pass:

1. **Learn.** For each list, compare every property with *seen*. A difference means the user changed it there, so it becomes the *agreed* value. If two lists changed the same property, the signed-in one wins.
2. **Apply.** Write the *agreed* value to every list that differs. Skip the signed-in list while the app is open.

Properties are independent: pin, archive, name, fork and progress. Progress (which conversation file, last activity) only moves forward in time.

A chat missing from a list is added, unless that chat was deleted on any account, or the list already shows the same conversation under another id. New copies leave out connectors, granted permissions and everything else in `PRIVATE_FIELDS`. A chat in "bypass permissions" mode arrives as "accept edits".

## Safety

- Files are written to a temporary file and then renamed, so the app never reads half a file.
- The signed-in account is checked again before each write, and the pass stops if it changed.
- A lock allows one writer at a time.
- The whole `claude-code-sessions` folder is copied once before the first change.

To go back: run `chatportage accounts uninstall`, quit Claude Desktop, and copy the contents of `~/.chatportage/backup-before-first-sync` over `claude-code-sessions`.

## Moving a chat

Each tool has a reader in `src/chatportage/agents` that turns its format into the same simple list: role, text, names of tools used. From there:

- **To Claude**: a new session file is written to `~/.claude/projects`, and Claude resumes it like any other. The original chat is not touched.
- **To anything else**: a Markdown handoff file. Antigravity, for example, stores chats in a private binary format, and writing to it could damage them.

If the chat is longer than `--max-chars`, the first message and the latest ones are kept.
