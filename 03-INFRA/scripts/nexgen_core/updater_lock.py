#!/usr/bin/env python3
"""Keeps two updates from running at once, and notices an update that was cut off.

One job: an update is one run per machine. The operating system's lock says whether another run is alive; a
sidecar note says who it is (the lock file itself cannot be read while it is held on Windows). A journal is
written before the engine moves and removed when the machine is whole again, so a run that finds one knows the
previous run died between two steps and the machine may be half-new. The journal lives in the state directory,
next to the lock, and carries only versions, commits, labels and a process id: no paths of a person's data.
"""
from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nexgen_core import process_table
from nexgen_core.errors import NexgenError
from nexgen_core.files import atomic_write_text
from nexgen_core.lock import HostLock, LockTimeoutError

LOCK_FILE = "nexgen-update.lock"
HOLDER_FILE = "nexgen-update.holder.json"
JOURNAL_FILE = "nexgen-update.journal.json"


class AlreadyRunning(NexgenError):
    """Another update holds the lock; `holder` is what it wrote about itself."""

    def __init__(self, holder: dict[str, Any]):
        who = f"pid {holder['pid']}" if holder.get("pid") else "another process"
        since = time.strftime("%Y-%m-%d %H:%M", time.localtime(holder["started"])) if holder.get("started") else "?"
        super().__init__(
            f"another update is already running on this machine ({who}, started {since}). "
            "Wait for it to finish, then run the update again"
        )
        self.holder = holder


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no readable note means no one to name: the caller reads {} as absent"
        return {}
    return data if isinstance(data, dict) else {}


def read_journal(state_dir: Path) -> dict[str, Any]:
    """The journal a cut-off update left, or {} when the machine was left whole."""
    return _read_json(state_dir / JOURNAL_FILE)


def write_journal(state_dir: Path, **fields: Any) -> None:
    """Records where the engine was before it moved. Written under the update lock, so no one else writes it."""
    atomic_write_text(state_dir / JOURNAL_FILE, json.dumps({**fields, "pid": os.getpid(), "at": time.time()}) + "\n")


def note(state_dir: Path, **fields: Any) -> None:
    """Adds to the journal what the update is about to do. Nothing without a journal: there is nothing to repair."""
    journal = read_journal(state_dir)
    if journal:
        write_journal(state_dir, **{**journal, **fields})


def mark_step(state_dir: Path, step: str) -> None:
    """Notes which step the update is on, so a cut-off one can say where it stopped."""
    note(state_dir, step=step)


def clear_journal(state_dir: Path) -> None:
    """The machine is whole again (updated, or put back): there is nothing left to repair."""
    with contextlib.suppress(FileNotFoundError):
        (state_dir / JOURNAL_FILE).unlink()


def running(state_dir: Path) -> bool:
    """Whether the update that wrote the holder note is still alive: its own doctor must not call it cut off."""
    pid = _read_json(state_dir / HOLDER_FILE).get("pid")
    try:
        return bool(pid) and any(entry.pid == pid for entry in process_table.running())
    except process_table.Unreadable:  # nexgen: allow reason="a holder nobody can look up counts as alive: no false alarm"
        return bool(pid)


@contextlib.contextmanager
def exclusive(state_dir: Path, *, command: str = "nexgen-update") -> Iterator[dict[str, Any]]:
    """Holds the update lock, or raises `AlreadyRunning` at once, naming who has it.

    Yields what a previous run that died left as its holder note (empty when the last run ended cleanly):
    the lock itself is the operating system's, so it never stays behind with a dead process.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    lock = HostLock(lock_path=state_dir / LOCK_FILE, timeout=0, command_name=command)
    try:
        lock.acquire()
    except LockTimeoutError:
        raise AlreadyRunning(_read_json(state_dir / HOLDER_FILE)) from None
    try:
        left_behind = _read_json(state_dir / HOLDER_FILE)
        atomic_write_text(state_dir / HOLDER_FILE, json.dumps({"pid": os.getpid(), "started": time.time(), "command": command}) + "\n")
        yield left_behind
    finally:
        with contextlib.suppress(OSError):  # nexgen: allow reason="the note is a courtesy for the next run; the lock below is what protects"
            (state_dir / HOLDER_FILE).unlink()
        lock.release()
