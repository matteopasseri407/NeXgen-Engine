"""A few seats per computer for heavy test runs, so parallel agents queue instead of freezing it.

One job: hand out one of N lock files to a test run and give it back at the end. The
test suite's `conftest.py` takes a seat, so a `pytest` typed by hand counts as much
as the one the contributor check starts. The gate takes the seat itself, before it
starts a proof run, so the wait is not counted against that run's time limit. The
seats only ever slow a run down: when they cannot be created, or one never frees up,
the run goes on without. Only a caller that asks for `required` hears about the latter.

`NEXGEN_TEST_SLOTS` sets how many (2 by default, 0 switches it off); CI has it off.
A killed run frees its seat by itself, because the system drops its lock.
"""
from __future__ import annotations

import os
import time
from collections.abc import Callable, MutableMapping
from pathlib import Path
from typing import TYPE_CHECKING

from nexgen_core.paths import resolve_state_dir

SLOTS_VAR = "NEXGEN_TEST_SLOTS"
#: Set on the process that holds a seat and inherited by its children: a pytest started
#: by a test must not wait for a second seat while its parent keeps the first.
HELD_VAR = "NEXGEN_TEST_SLOT_HELD"
DEFAULT_SLOTS = 2
#: A hung run must not stop every other one for good.
MAX_WAIT_SECONDS = 3600.0
FOLDER = "nexgen-test-slots"

if TYPE_CHECKING:  # imported where it is used: the gate also runs where filelock is not installed
    from filelock import FileLock


class SlotsBusy(Exception):
    """No seat freed up in time: the computer was busy, which says nothing about the code."""


def slot_dir() -> Path:
    """Where this computer's seats are. Resolve it before anything redirects the home."""
    return resolve_state_dir() / FOLDER


def slot_count(env: MutableMapping[str, str]) -> int:
    """How many runs may be heavy at once; 0 means no limit."""
    value = env.get(SLOTS_VAR, "").strip()
    if not value:
        return 0 if env.get("CI") else DEFAULT_SLOTS
    try:
        return max(0, int(value))
    except ValueError:  # nexgen: allow reason="a mistyped number means the default, never a run that does not start"
        return DEFAULT_SLOTS


def _free_slot(directory: Path, count: int) -> FileLock | None:
    """The first seat nobody holds, now taken, or None when all are busy. OSError: no seats here."""
    from filelock import FileLock, Timeout

    directory.mkdir(parents=True, exist_ok=True)
    for number in range(count):
        lock = FileLock(str(directory / f"slot-{number}.lock"), preserve_lock_file=True)
        try:
            lock.acquire(timeout=0)
        except Timeout:  # nexgen: allow reason="a busy seat is the normal answer; the next one is tried"
            continue
        return lock
    return None


def take_slot(directory: Path, say: Callable[[str], None], env: MutableMapping[str, str] | None = None,
              *, poll: float = 1.0, max_wait: float = MAX_WAIT_SECONDS, required: bool = False) -> FileLock | None:
    """Wait for a seat and return its lock to release later; None means run without one.

    `env` is the environment of the run that gets the seat: it is marked there, so a pytest
    started with it takes no second one. With `required`, a wait that runs out raises
    `SlotsBusy` instead of letting the run go on.
    """
    env = os.environ if env is None else env
    count = slot_count(env)
    if not count or env.get(HELD_VAR):
        return None
    deadline = time.monotonic() + max_wait
    waiting = False
    while True:
        try:
            lock = _free_slot(directory, count)
        except (OSError, ImportError) as exc:
            say(f"test slots unavailable ({exc}): running without one")
            return None
        if lock is not None:
            env[HELD_VAR] = "1"
            return lock
        if time.monotonic() >= deadline:
            if required:
                raise SlotsBusy(f"no test slot freed up in {max_wait:.0f}s")
            say(f"no test slot freed up in {max_wait:.0f}s: running without one")
            return None
        if not waiting:
            say(f"waiting for a test slot: {count} heavy run(s) already on this computer ({SLOTS_VAR}=0 skips the wait)")
            waiting = True
        time.sleep(poll)


def release_slot(lock: FileLock | None, env: MutableMapping[str, str] | None = None) -> None:
    """Give the seat back."""
    if lock is None:
        return
    lock.release()
    (os.environ if env is None else env).pop(HELD_VAR, None)
