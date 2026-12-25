"""Removes the lock files a killed git left in a repository, and only those.

One job: git leaves `index.lock` (or a lock on a branch) behind when it is killed, and refuses every command after
that. A lock is removed when it is younger than the update that was cut off and no git is working in the folder any
more: a git the kill missed is waited for, and one that stays is left alone.
"""
from __future__ import annotations

import time
from pathlib import Path

from nexgen_core import folder_users, process_table
from nexgen_core.i18n import t
from nexgen_core.updater_errors import UpdateError

#: How long a git that outlived the update gets to finish, and how old a lock has to be where processes cannot be listed.
WAIT_SECONDS = 60.0
#: Clocks of files and of processes can disagree by this much.
SLACK_SECONDS = 2.0


def _locks(u, repo: Path, since: float) -> list[Path]:
    found: list[Path] = []
    for which in ("--absolute-git-dir", "--git-common-dir"):
        said = u._git(repo, "rev-parse", which, check=False).stdout.strip()
        if said:
            folder = (repo / said).resolve()
            found += [*folder.glob("*.lock"), *(folder / "refs").rglob("*.lock")]
    return sorted({lock for lock in found if _written(lock) >= since - SLACK_SECONDS})


def _written(lock: Path) -> float:
    try:
        return lock.stat().st_mtime
    except OSError:  # nexgen: allow reason="released while we looked: older than anything, so not ours to remove"
        return 0.0


def _git_at_work(repo: Path) -> bool | None:
    """Whether a git runs in this folder. None: this system cannot say."""
    try:
        inside = {process.pid for process in folder_users.using(repo, folder_users.running())}
        return any(
            entry.pid in inside and entry.name.lower().startswith("git") and "fsmonitor--daemon" not in entry.argv
            for entry in process_table.running()
        )
    except (folder_users.Unreadable, process_table.Unreadable):  # nexgen: allow reason="None is the answer: the caller waits for the lock to age"
        return None


def clear(u, repo: Path, since: float) -> None:
    """Removes the locks left since `since`, once nothing can be holding them."""
    deadline = time.monotonic() + WAIT_SECONDS
    while locks := _locks(u, repo, since):
        busy = _git_at_work(repo)
        if busy is False or (busy is None and time.time() - max(map(_written, locks)) > WAIT_SECONDS):
            for lock in locks:
                lock.unlink(missing_ok=True)
            return
        if time.monotonic() > deadline + SLACK_SECONDS:
            raise UpdateError(t("Another program is still working in {folder}. Wait a minute, then run 'nexgen update --yes' again.", folder=repo))
        time.sleep(0.5)
