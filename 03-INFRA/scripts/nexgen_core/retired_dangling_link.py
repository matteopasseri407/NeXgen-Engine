"""Removes the `agent-sync` link left pointing at a script the engine deleted.

One job: an early cutover linked `~/.local/bin/agent-sync` to `scripts/agent-sync.ps1`. The script is gone and
the engine now writes `agent-sync.cmd` on Windows, so the link only offers a command that cannot start.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from nexgen_core.i18n import t


def retire(home: Path, log: Callable[[str], None]) -> None:
    """Removes it only when it is a link, to that script name, and the script is not there."""
    link = home / ".local" / "bin" / "agent-sync"
    if not link.is_symlink() or link.exists():
        return
    if Path(os.readlink(link)).name != "agent-sync.ps1":
        return
    link.unlink()
    log(t("Removed {path}: it pointed at a script that no longer exists", path=link))
