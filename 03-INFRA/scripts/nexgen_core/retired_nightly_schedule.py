"""Removes the nightly timer installed by older engine versions.

One job: retire the engine-owned nightly schedule during sync, so removing its
installer does not leave an orphan that continues to run.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from nexgen_core import scheduler

SERVICE = "nexgen-nightly.service"
TIMER = "nexgen-nightly.timer"
TASK = "KnowledgeVault Agent Nightly"
WRAPPER = "start-agent-nightly-hidden.vbs"


def _retire_linux(home: Path, log: Callable[[str], None]) -> None:
    """Disable and remove the old user timer if its unit declares the old nightly job."""
    unit_dir = home / ".config" / "systemd" / "user"
    service, timer = unit_dir / SERVICE, unit_dir / TIMER
    try:
        ours = timer.is_file() and "Nightly agent CLI and Orca" in timer.read_text(encoding="utf-8")
        link = unit_dir / "timers.target.wants" / TIMER
        ours = ours or link.is_symlink()
        if not ours:
            return
        systemctl = scheduler._resolve_cmd("systemctl")
        if systemctl:
            scheduler._run_external([systemctl, "--user", "disable", "--now", TIMER], timeout=30)
        if timer.is_file() and "Nightly agent CLI and Orca" in timer.read_text(encoding="utf-8"):
            timer.unlink()
        if service.is_file() and "Nightly agent CLI and Orca" in service.read_text(encoding="utf-8"):
            service.unlink()
        if link.is_symlink():
            link.unlink()
        if systemctl:
            scheduler._run_external([systemctl, "--user", "daemon-reload"], timeout=30)
        log("retired nightly schedule: removed the old systemd timer")
    except OSError as exc:  # nexgen: allow reason="a timer that cannot be retired now is retried on the next sync"
        log(f"retired nightly schedule: could not remove old systemd timer ({type(exc).__name__})")


def retire(home: Path, log: Callable[[str], None]) -> None:
    """Remove the prior Linux timer or Windows task, without touching unrelated schedules."""
    if sys.platform.startswith("linux"):
        _retire_linux(home, log)
    elif sys.platform == "win32":
        if scheduler._delete_scheduled_task(TASK):
            log("retired nightly schedule: removed the old Windows task")
        wrapper = home / ".local" / "state" / WRAPPER
        try:
            if wrapper.is_file() and "KnowledgeVault Agent Nightly" in wrapper.read_text(encoding="utf-8"):
                wrapper.unlink()
                log("retired nightly schedule: removed the old Windows wrapper")
        except OSError as exc:  # nexgen: allow reason="a wrapper that cannot be removed now is retried on the next sync"
            log(f"retired nightly schedule: could not remove old Windows wrapper ({type(exc).__name__})")
