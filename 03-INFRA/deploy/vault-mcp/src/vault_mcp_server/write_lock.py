"""The lock a write holds from its first look at the worktree to its commit.

One job: take an exclusive file lock, or fail without letting the caller write.
Why it exists: with dozens of writers on one vault the lock is the queue. A write that goes on without it
can overwrite the one before it and nobody notices, so there is no "best effort" here: on Windows, where
the system call gives up on its own, this module keeps asking for a bounded time and then refuses.
"""
from __future__ import annotations

import contextlib
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path

#: The file the lock lives in, inside the Git directory. provision-vault-repo.sh names the same one.
LOCK_FILE_NAME = "nexgen-write.lock"
#: How long a Windows writer waits for its turn before it is told to retry.
WINDOWS_WAIT_SECONDS = 60.0
WINDOWS_RETRY_SECONDS = 0.05


class WriteLockBusy(RuntimeError):
    """The lock could not be taken: nothing was written."""


def _lock_windows(fd: int) -> None:
    """Ask for the first byte of the file until it is ours or the wait is over."""
    import msvcrt

    deadline = time.monotonic() + WINDOWS_WAIT_SECONDS
    while True:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if time.monotonic() >= deadline:
                raise WriteLockBusy(
                    "Other writes are still holding the vault lock. Nothing was written: retry in a few seconds."
                ) from exc
        time.sleep(WINDOWS_RETRY_SECONDS)


def _unlock_windows(fd: int) -> None:
    import msvcrt

    with contextlib.suppress(OSError):
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


def _lock_posix(fd: int) -> None:
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_EX)


def _unlock_posix(fd: int) -> None:
    import fcntl

    with contextlib.suppress(OSError):
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def held(lock_path: Path) -> Iterator[None]:
    """Run the block while holding the exclusive lock on `lock_path`."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
    windows = sys.platform == "win32"
    try:
        (_lock_windows if windows else _lock_posix)(fd)
        try:
            yield
        finally:
            (_unlock_windows if windows else _unlock_posix)(fd)
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
