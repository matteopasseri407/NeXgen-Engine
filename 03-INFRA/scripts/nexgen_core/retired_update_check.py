"""Removes what 3.4.0 left to run its update notice: its files and its systemd timer.

One job: the notice is gone from the engine, so a logon script, an autostart entry or a timer that still
calls `tool update-notifier` starts a command that does nothing at every sign-in. Each file is recognised
by what it says, not by its name: a file with the same name that holds anything else is the person's.
The timer is disabled while its file is still there, with the runner the scheduler hands over (none where
host changes are off); the Windows scheduled task belongs to the scheduler.
"""
from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

#: What 3.4.0 wrote into those files, at least one per file. The timer names the notice only in Italian.
_SIGNS = ("update-notifier", "NeXgen Engine Update Check", "NeXgen Update Check", "aggiornamenti NeXgen Engine")
_TIMER = "nexgen-update-check.timer"


def _candidates(home: Path) -> list[Path]:
    roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    startup = roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    systemd = home / ".config" / "systemd" / "user"
    return [
        startup / "NeXgen Update Check.vbs",
        home / ".local" / "state" / "nexgen-update-check-hidden.vbs",
        home / ".config" / "autostart" / "nexgen-update-check.desktop",
        systemd / "nexgen-update-check.service",
        systemd / _TIMER,
    ]


def _carries_signs(path: Path) -> bool:
    """True when the file says it belongs to the retired notice. Raises OSError when it cannot be read."""
    return any(sign in path.read_text(encoding="utf-8", errors="replace") for sign in _SIGNS)


def _retire_timer(home: Path, log: Callable[[str], None], systemctl: str, run: Callable[..., subprocess.CompletedProcess]) -> bool:
    """Stops and disables the notice's timer; True when there was one of ours to retire.

    Ours is a timer file that carries the signs, or an enablement link left with no timer file behind it.
    """
    systemd = home / ".config" / "systemd" / "user"
    timer, link = systemd / _TIMER, systemd / "timers.target.wants" / _TIMER
    try:
        ours = _carries_signs(timer) if timer.is_file() else link.is_symlink()
        if not ours:
            return False
        done = run([systemctl, "--user", "disable", "--now", _TIMER], timeout=60)
        if done.returncode != 0:
            log(f"retired update check: systemctl could not disable {_TIMER}: {(done.stderr or done.stdout).strip()}")
        if link.is_symlink():
            link.unlink()
    except OSError as exc:  # nexgen: allow reason="a timer that cannot be retired now is retried on the next cycle and never blocks the install"
        log(f"retired update check: cannot disable {_TIMER} ({type(exc).__name__})")
        return False
    return True


def remove_update_check_files(
    home: Path,
    log: Callable[[str], None],
    systemctl: str | None = None,
    run: Callable[..., subprocess.CompletedProcess] | None = None,
) -> None:
    """Disables the retired timer, deletes the notice's files that carry its signs; anything else stays."""
    retired = bool(systemctl and run) and _retire_timer(home, log, systemctl, run)
    for path in _candidates(home):
        if not path.is_file():
            continue
        try:
            if not _carries_signs(path):
                continue
            path.unlink()
        except OSError as exc:  # nexgen: allow reason="a file the system holds open is retried on the next cycle and never blocks the install"
            log(f"retired update check: cannot remove {path.name} ({type(exc).__name__})")
            continue
        log(f"retired update check: removed {path.name}, the engine no longer shows update notices")
    if retired:
        run([systemctl, "--user", "daemon-reload"], timeout=30)
