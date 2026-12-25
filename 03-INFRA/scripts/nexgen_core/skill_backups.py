"""The set-aside copies of a skill view: what they are called, and how many survive.

One job: name the backup next to a live path, and prune the oldest ones so a
flapping skill view cannot pile one copy per guard cycle next to itself. It was
the bottom half of `skill_sources.py`; it moved here when that file reached its
size ceiling and the github fetch had to grow, and it is the same behavior under
the same tests.

Two shapes of name are pruned, because two writers make them: `<name>.bak-<stamp>`
from the materializer, and `<name>.pre-<tag>-<stamp>.bak` from `files.backup_file`.
"""
from __future__ import annotations

import os
import shutil
import stat
import time
from pathlib import Path

#: How many set-aside skill views survive rotation next to the live one.
SKILL_BACKUP_KEEP = 3


def next_backup_path(path: Path) -> Path:
    """A free backup path next to `path`."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.name}.bak-{stamp}")
    n = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.bak-{stamp}-{n}")
        n += 1
    return candidate


def is_link(path: Path) -> bool:
    """A symlink or a Windows junction: removed with `unlink`, which never touches what it points to."""
    try:
        info = os.lstat(path)
    except OSError:  # nexgen: allow reason="what cannot be looked at is not a link: there is nothing to unlink"
        return False
    # The reparse tag, not `os.path.isjunction`: Python 3.11 has no such call, and its rmtree follows a junction.
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def prune_skill_backups(path: Path) -> None:
    """Drops rotated-out set-aside views, oldest first."""
    seen: set[Path] = set()
    for pattern in (f"{path.name}.bak-*", f"{path.name}.pre-*.bak"):
        seen.update(path.parent.glob(pattern))
    ordered = sorted(seen)
    for old in ordered[: max(len(ordered) - SKILL_BACKUP_KEEP, 0)]:
        # unlink() drops files, symlinks AND junctions without touching
        # any target (rmtree would follow a junction into a live tree).
        try:
            if is_link(old) or old.is_file():
                old.unlink()
            else:
                shutil.rmtree(old)
        except OSError:  # nexgen: allow reason="a backup the system still holds open is not a sync failure: the next prune tries again"
            pass
