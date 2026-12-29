"""Small file helpers shared by every module."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from .paths import deep


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def write_text(path: Path, text: str) -> None:
    """Write through a temporary file so a reader never sees half a file."""
    path = deep(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".chatportage-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, separators=(",", ":")))


class Log:
    """Prints to the terminal, if there is one, and appends to a size-capped file."""

    MAX_BYTES = 2_000_000

    def __init__(self, path: Path | None):
        self.path = path

    def __call__(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {message}"
        if sys.stdout:  # None under pythonw
            print(line)
        if self.path is None:
            return
        with suppress(OSError):  # the log may be open elsewhere; that must not stop the sync
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size > self.MAX_BYTES:
                os.replace(self.path, self.path.with_suffix(".old.log"))
        with suppress(OSError), open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


class AlreadyRunning(RuntimeError):
    pass


class Lock:
    """One writer at a time. The OS releases it if the process dies."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self) -> Lock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = open(self.path, "a+")
        try:
            if sys.platform == "win32":
                import msvcrt

                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise AlreadyRunning("chatportage is already running") from None
        return self

    def __exit__(self, *_: object) -> None:
        self.file.close()
