"""What an upgrade could not clean by itself: entries pointing at a removed launcher, and the retired task.

One job: the engine rewrites or removes what it can decide; this names the rest with the one thing to do.
Read-only.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from nexgen_core import retired_launchers, scheduler
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity


def _shortcut_folders(home: Path) -> list[Path]:
    """Where a person's Windows shortcuts live: Start menu (with Startup), taskbar pins, desktop."""
    roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "Microsoft"
    return [roaming / "Windows" / "Start Menu", roaming / "Internet Explorer" / "Quick Launch",
            home / "Desktop", home / "OneDrive" / "Desktop"]


def _shortcut_names_one(data: bytes, names: list[str]) -> bool:
    """Whether a `.lnk` carries the path of one of these launchers, written either way a shortcut writes text."""
    lowered = data.lower()
    paths = [f".local\\bin\\{name}{end}" for name in names for end in (".cmd", ".ps1")]
    return any(path.encode(encoding) in lowered for path in paths for encoding in ("ascii", "utf-16-le"))


def _dangling(home: Path, names: list[str]) -> list[str]:
    """The entries and shortcuts that run a launcher which is not there. An unreadable file is listed too."""
    found = []
    for entry in retired_launchers.desktop_entries(home):
        text = entry.read_bytes().decode("utf-8", errors="replace")
        if retired_launchers.references(text, home, names):
            found.append(str(entry))
    for folder in _shortcut_folders(home):
        for link in sorted(folder.rglob("*.lnk")) if folder.is_dir() else []:
            if link.is_file() and _shortcut_names_one(link.read_bytes(), names):
                found.append(str(link))
    return found


def check_retired_launcher_links(home: Path) -> CheckOutcome:
    """Does any menu entry or shortcut still run a launcher this engine removed?"""
    names = retired_launchers.missing(home)
    found = _dangling(home, names) if names else []
    if not found:
        return CheckOutcome(id="host.retired_launcher_links", severity=Severity.OK,
                            message=t("No menu entry or shortcut points at a command the engine removed"))
    return CheckOutcome(
        id="host.retired_launcher_links",
        severity=Severity.WARN,
        message=t("Menu entries or shortcuts point at a command the engine removed: {files}", files="; ".join(found[:8])),
        action=t("Edit each one so that it starts the program itself, or delete it."),
    )


def check_retired_update_task() -> CheckOutcome | None:
    """Is the 3.4.0 update-check task still registered because Windows refused to delete it?"""
    if sys.platform != "win32" or scheduler.host_mutations_disabled():
        return None
    task = scheduler.LEGACY_UPDATE_CHECK_TASK
    if scheduler._run_external(["schtasks.exe", "/Query", "/TN", task]).returncode != 0:
        return None
    return CheckOutcome(
        id="host.retired_update_task",
        severity=Severity.WARN,
        message=t("The retired task '{task}' is still registered in Windows.", task=task),
        action=t("From an administrator terminal run: {command}", command=f'schtasks /Delete /TN "{task}" /F'),
    )
