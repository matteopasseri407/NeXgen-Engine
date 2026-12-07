"""Removes the files 3.4.0 left to run its update notice.

One job: the notice is gone from the engine, so a logon script, an autostart entry or a timer that still
calls `tool update-notifier` starts a command that does nothing at every sign-in. Each file is recognised
by what it says, not by its name: a file with the same name that holds anything else is the person's.
Only files change here: the scheduled task and the timer's enablement belong to the scheduler.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

#: What 3.4.0 wrote into every one of those files.
_SIGNS = ("update-notifier", "NeXgen Engine Update Check", "NeXgen Update Check")


def _candidates(home: Path) -> list[Path]:
    roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    startup = roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    systemd = home / ".config" / "systemd" / "user"
    return [
        startup / "NeXgen Update Check.vbs",
        home / ".local" / "state" / "nexgen-update-check-hidden.vbs",
        home / ".config" / "autostart" / "nexgen-update-check.desktop",
        systemd / "nexgen-update-check.service",
        systemd / "nexgen-update-check.timer",
    ]


def remove_update_check_files(home: Path, log: Callable[[str], None]) -> None:
    """Deletes the retired notice's files that carry its signs; anything else stays."""
    for path in _candidates(home):
        if not path.is_file():
            continue
        try:
            if not any(sign in path.read_text(encoding="utf-8", errors="replace") for sign in _SIGNS):
                continue
            path.unlink()
        except OSError as exc:  # nexgen: allow reason="a file the system holds open is retried on the next cycle and never blocks the install"
            log(f"retired update check: cannot remove {path.name} ({type(exc).__name__})")
            continue
        log(f"retired update check: removed {path.name}, the engine no longer shows update notices")
