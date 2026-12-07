"""One doctor line: an engine task, wrapper or launcher on Windows still in an old form."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from nexgen_core import scheduler, scheduler_startup
from nexgen_core.checks.host_checks import _engine_launchers
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.scheduler_templates import WINDOWS_TASKS, task_is_hidden

_WRAPPERS = ("start-agent-sync-hidden.vbs", "start-agent-heartbeat-hidden.vbs")


def _old_tasks() -> list[str]:
    """The installed engine tasks that do not go through `wscript.exe`."""
    if scheduler.host_mutations_disabled():  # a sandbox never reads the real Task Scheduler
        return []
    old = []
    for name in WINDOWS_TASKS:
        answer = scheduler._run_external(["schtasks.exe", "/Query", "/TN", name, "/XML"])
        if answer.returncode == 0 and not task_is_hidden(answer.stdout):
            old.append(name)
    return old


def _old_files(home: Path) -> list[str]:
    """Wrappers that run with a visible window, and launchers of an earlier shape."""
    old = []
    for name in _WRAPPERS:
        path = home / ".local" / "state" / name
        if path.is_file() and ", 0, True" not in path.read_text(encoding="utf-8", errors="replace"):
            old.append(name)
    for path in _engine_launchers(home / ".local" / "bin"):
        if path.suffix == ".cmd" and ":nexgen_done" not in path.read_text(encoding="utf-8", errors="replace"):
            old.append(path.name)
    return old


def _startup_problems(home: Path) -> list[str]:
    """Backups in the Startup folder, and a Startup script doubling the logon task."""
    roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    startup = scheduler_startup.startup_script(roaming)
    found = [path.name for path in sorted(startup.parent.glob("KnowledgeVault*.bak"))]
    if scheduler_startup.is_engine_startup_script(startup) and not scheduler.host_mutations_disabled():
        query = ["schtasks.exe", "/Query", "/TN", WINDOWS_TASKS[1]]
        if scheduler._run_external(query).returncode == 0:
            found.append(t("{name} (a second start at sign-in)", name=startup.name))
    return found


def check_windows_forms(home: Path) -> CheckOutcome:
    """Is everything that starts the engine in the background on Windows in the current form?"""
    if sys.platform != "win32":
        return CheckOutcome(id="host.windows_forms", severity=Severity.SKIPPED,
                            message=t("Windows tasks and launchers are checked on Windows only."))
    old = _old_tasks() + _old_files(home) + _startup_problems(home)
    if old:
        return CheckOutcome(
            id="host.windows_forms", severity=Severity.BROKEN,
            message=t("Old-form engine tasks or launchers, which can open a console window: {names}",
                      names=", ".join(old)),
            action=t("Run 'nexgen sync': it rewrites them."))
    return CheckOutcome(id="host.windows_forms", severity=Severity.OK,
                        message=t("Engine tasks and launchers are in the current form."))
