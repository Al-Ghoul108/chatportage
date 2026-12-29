# chatportage

[![CI](https://github.com/Al-Ghoul108/chatportage/actions/workflows/ci.yml/badge.svg)](https://github.com/Al-Ghoul108/chatportage/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)
[![Release](https://img.shields.io/github/v/release/Al-Ghoul108/chatportage)](https://github.com/Al-Ghoul108/chatportage/releases)

Keep your AI coding chats with you when you change **accounts** or **tools**.

- **Change account.** Claude Desktop keeps a separate Code-tab list for each account, so after switching, your chats, pins, names and forks look lost. `chatportage` keeps the lists the same on all your accounts.
- **Change tool.** Start in OpenCode, continue in Antigravity, finish in Claude. `chatportage` reads chats from five tools and hands them to any other.

Runs on Windows, macOS and Linux. Python 3.10 or newer, no other dependencies, no network access.

> Unofficial project, not affiliated with Anthropic, OpenAI, Google or OpenCode. Use it only with accounts you own.

## Install

```sh
pipx install git+https://github.com/Al-Ghoul108/chatportage
```

`uv tool install git+https://github.com/Al-Ghoul108/chatportage` works too.

**[Usage guide](docs/usage.md)** · [How it works](docs/how-it-works.md) · [Changelog](CHANGELOG.md)

## Same chats on every account

```sh
chatportage accounts status          # what each account has, and what would change
chatportage accounts sync --dry-run  # the same, for the first sync
chatportage accounts install         # keep them in sync from now on
```

The first sync backs up all your lists to `~/.chatportage`, then treats the account you are signed in to as the correct one. After that, a change made on any account reaches the others within seconds. `chatportage accounts uninstall` stops it.

The chats themselves are already shared: Claude Code stores them once per computer. Only the lists differ, and only the lists are changed.

**Codex (experimental).** ChatGPT Desktop can lose its Codex projects after an account switch ([openai/codex#60364](https://github.com/openai/codex/issues/60364)). `chatportage codex-projects` shows what can be restored. Quit the app, then add `--apply`.

## Continue a chat in another tool

```sh
chatportage list "login bug"
chatportage move opencode:ses_abc123 --to antigravity
chatportage move antigravity:1f0c9a2e --to claude
```

| Tool | Read chats from | Continue chats in |
|---|---|---|
| Claude Code / Claude Desktop | yes | yes, as a native session |
| OpenCode | yes | with a handoff file |
| Antigravity | yes | with a handoff file |
| Codex | yes (tested on sample files only) | with a handoff file |
| Gemini CLI | yes | with a handoff file |
| ChatGPT, or any other assistant | – | with a handoff file |

A handoff file is Markdown: the opening request, the latest messages, the project folder, and a short note telling the next assistant how to pick up. `chatportage` prints the sentence to paste. Tool output and hidden reasoning are left out. Anything that looks like a key or password is replaced, but check the file before you share it.

## How the account sync differs

Other tools solve this problem too, and you may prefer one of them (see [Alternatives](#alternatives)). The choices made here:

- **It merges properties, not files.** Whole-file copying lets the newest file win, so a file the app merely rewrote can bring back an old pin or name. `chatportage` remembers the last state, so only a real change spreads. Rename a chat on one account and pin it on another, and you keep both.
- **Permissions and connectors stay put.** They belong to one account and are never copied to another.
- **It never writes the list in use.** The app would overwrite it. That list is updated after you switch away or quit.
- **It never deletes.** A chat you delete on one account stays on the others.

[How it works](docs/how-it-works.md) has the details.

## Good to know

- Everyone who can use your computer account sees all the synced chats, whichever Claude account is signed in. Don't use it to mix work and personal accounts if your employer forbids that.
- Resuming a chat from another account can show *"Claude can't use thinking from another organization"*. That is expected: the messages stay, only the hidden reasoning is dropped.
- Automated tests pass on Windows, macOS and Linux, but it is used day to day only on Windows so far. Reports from macOS and Linux are welcome.
- These apps don't document their storage, so an update can break a reader. Please [open an issue](https://github.com/Al-Ghoul108/chatportage/issues) with the app version.

## Alternatives

Account lists: [claude-code-multi-account-bridge](https://github.com/ramonmazinga/claude-code-multi-account-bridge), [continuous-claude-desktop-code](https://github.com/lend-a-villin/continuous-claude-desktop-code), [Cloader](https://github.com/FouadDim/Cloader), [ccdejavu](https://github.com/wjames111/ccdejavu).

Moving chats between tools: [session-migrate](https://github.com/xhluca/session-migrate) supports far more tools, with native sessions on Linux. [showagent](https://github.com/aytzey/showagent) adds a terminal interface.

`chatportage` shares no code with them. They helped show which approaches work.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Adding a tool takes one small file. Licensed under [MIT](LICENSE).
