# Contributing

```sh
git clone https://github.com/Al-Ghoul108/chatportage
cd chatportage
python -m pip install -e . pytest ruff mypy
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

Tests run in temporary folders and never touch your real chats.

## Adding a tool

1. Write `src/chatportage/agents/<tool>.py` with a `name`, `chats()` and `messages(chat)`. `gemini.py` is a short example.
2. Add it to `AGENTS` in `src/chatportage/agents/__init__.py`.
3. Add a test with a small made-up chat in that tool's real layout.

Open databases read-only, and never read credentials. Don't put real chats, account ids or emails in issues, tests or pull requests.
