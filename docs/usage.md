# Usage guide

Every command has built-in help: `chatportage --help`, `chatportage move --help`.

## Install, update, remove

You need Python 3.10 or newer and [pipx](https://pipx.pypa.io).

```sh
pipx install git+https://github.com/Al-Ghoul108/chatportage
pipx upgrade chatportage
pipx uninstall chatportage
```

Before removing it, run `chatportage accounts uninstall` if you turned on the background sync.

## Find a chat

```sh
chatportage list                          # the 20 newest chats from every tool
chatportage list "login bug"              # words in the title or project folder
chatportage list --agent opencode         # one tool only
chatportage list --limit 100
```

Example output:

```
2026-12-28 14:02  opencode:ses_abc123
    Fix the login redirect  [/home/me/shop]
```

`opencode:ses_abc123` is the chat's id. Any unique start of it works too.

Tools: `claude`, `codex`, `opencode`, `antigravity`, `gemini`.

## Continue a chat in another tool

### In Claude

```sh
chatportage move opencode:ses_abc123 --to claude
```

This creates a new Claude session and prints two ways to open it: a terminal command, and a link for the desktop app. The original chat is not changed.

If the project is in a different folder now, add `--folder /path/to/project`.

### In Antigravity, OpenCode, Codex, Gemini CLI or ChatGPT

```sh
chatportage move claude:1f0c9a2e --to antigravity
```

This writes a Markdown file and prints one sentence. Open the other tool in the same project and paste the sentence. If the tool cannot read files on your computer, such as ChatGPT in a browser, attach the file instead.

### Options

| Option | Meaning |
|---|---|
| `--to TOOL` | `claude` makes a native session. Any other name makes a handoff file. |
| `--folder PATH` | Project folder for the new Claude session |
| `--output PATH` | Where to save the handoff file. Default: `~/.chatportage/handoffs` |
| `--max-chars N` | How much text to carry. Default: 60000 |
| `--keep-secrets` | Do not hide keys and passwords |

## Keep the same chats on every Claude account

1. Sign in to the account whose pins and names are correct.
2. See what would change:

   ```sh
   chatportage accounts status
   ```

3. Turn on the background sync:

   ```sh
   chatportage accounts install
   ```

It starts at every login. Changes reach your other accounts within seconds, and you see them when you switch.

| Command | What it does |
|---|---|
| `accounts status` | Shows each account and what would change. Writes nothing. |
| `accounts sync --dry-run` | Previews one sync |
| `accounts sync` | Syncs once |
| `accounts watch` | Syncs until you press Ctrl+C |
| `accounts install` | Syncs in the background from login |
| `accounts uninstall` | Stops the background sync |

Don't run it next to another tool that syncs the same lists.

## Restore Codex projects (experimental)

```sh
chatportage codex-projects           # preview
chatportage codex-projects --apply   # quit ChatGPT/Codex first
```

Only missing entries are added. A backup is saved next to the original file.

## Files it creates

All in `~/.chatportage`:

| File | Contents |
|---|---|
| `accounts.json` | What each list looked like after the last sync |
| `accounts.log` | What was changed, and when |
| `backup-before-first-sync` | Your original lists |
| `handoffs` | Handoff files |

These files hold chat titles or text, so treat them as private.

## Troubleshooting

**"Claude Desktop's chat list was not found."** Open the Code tab once. If your data is somewhere else, set `CHATPORTAGE_CLAUDE_DATA` to the folder that contains `claude-code-sessions`.

**"chatportage is already running."** The background sync is on, so there is nothing to do.

**A change does not show on the account I am using.** The list in use is updated after you switch away or quit Claude Desktop.

**"Claude can't use thinking from another organization."** Expected when you resume a chat from another account. The messages stay; only the hidden reasoning is dropped.

**I want my old lists back.** See [How it works](how-it-works.md#safety).
