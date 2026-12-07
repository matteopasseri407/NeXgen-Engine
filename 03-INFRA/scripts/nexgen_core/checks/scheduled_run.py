"""Checks of how the scheduled sync actually went, not of how it is set up.

On 4.0.0 every Linux run exited 2 while the doctor said FAIL=0: the timers were armed and the unit's folder existed.
Linux is judged by the unit's own result and by the age of the last completed cycle; Windows by the age only,
because the record of a task does not say whether the cycle ran to the end.
"""
from __future__ import annotations

import re
import shutil
import sys
import time
from pathlib import Path

from nexgen_core.beat import LIVENESS_FILE_NAME, MAX_LIVENESS_AGE_HOURS, _just_booted
from nexgen_core.checks.host_checks import UNITS, _systemctl, _user_bus_unreachable
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.scheduler import host_mutations_disabled

_CHECK = "host.scheduled_run"
_OVERRIDE_CHECK = "host.unit_override"
_SYNC_UNIT = UNITS[0]


def _schedule_file(home: Path) -> Path | None:
    """The file that shows a recurring sync was installed here, None where this platform has none."""
    if sys.platform == "win32":
        return home / ".local" / "state" / "start-agent-sync-hidden.vbs"
    if sys.platform.startswith("linux"):
        return home / ".config" / "systemd" / "user" / _SYNC_UNIT
    return None


def _unit_result() -> tuple[dict[str, str] | None, bool]:
    """What systemd recorded about the last run, and whether it could be asked at all."""
    if host_mutations_disabled() or shutil.which("systemctl") is None:  # a sandbox never asks the real systemd
        return None, False
    code, text = _systemctl(["show", _SYNC_UNIT, "--property=Result", "--property=ExecMainStatus"])
    if code != 0 or _user_bus_unreachable(text):
        return None, False
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line), True


def _hours_since_completed(state_dir: Path) -> float | None:
    """Hours since a cycle last reached the end, None when none is recorded or the record is unreadable."""
    try:
        first = (state_dir / LIVENESS_FILE_NAME).read_text(encoding="utf-8").splitlines()[0]
        return (time.time() - float(first.strip())) / 3600
    except (OSError, ValueError, IndexError):  # nexgen: allow reason="no readable record is its own answer below; the heartbeat alerts on a corrupt one"
        return None


def check_scheduled_run(home: Path, state_dir: Path) -> CheckOutcome:
    """Did the last scheduled sync work, and recently enough?"""
    installed = _schedule_file(home)
    if installed is None or not installed.is_file():
        return CheckOutcome(id=_CHECK, severity=Severity.SKIPPED,
                            message=t("No recurring sync is installed here: its last run was not checked."))
    asked = True
    if sys.platform != "win32":
        result, asked = _unit_result()
        if result is not None and result.get("Result", "success") != "success":
            return CheckOutcome(
                id=_CHECK, severity=Severity.BROKEN,
                message=t("The last scheduled sync failed ({result}, exit code {code}).",
                          result=result["Result"], code=result.get("ExecMainStatus", "?")),
                action=t("Run 'nexgen sync', and if the next run fails too read 'journalctl --user -u {unit}'.",
                         unit=_SYNC_UNIT))
    hours = _hours_since_completed(state_dir)
    if hours is None:
        return CheckOutcome(id=_CHECK, severity=Severity.UNDETERMINED,
                            message=t("No completed sync is recorded here yet."),
                            action=t("Run 'nexgen sync' once, then 'nexgen doctor' again."))
    # A machine just switched on has not had its turn yet.
    if hours > MAX_LIVENESS_AGE_HOURS and not _just_booted(MAX_LIVENESS_AGE_HOURS * 3600):
        return CheckOutcome(
            id=_CHECK, severity=Severity.BROKEN,
            message=t("No sync has completed for {hours} hours: the scheduled one is not working.",
                      hours=f"{hours:.0f}"),
            action=t("Run 'nexgen sync' and read the lines marked [ERROR] to see why."))
    if not asked:
        return CheckOutcome(id=_CHECK, severity=Severity.UNDETERMINED,
                            message=t("A sync completed recently, but systemd could not be asked how the scheduled one ended."))
    return CheckOutcome(id=_CHECK, severity=Severity.OK, message=t("The scheduled sync ran recently and did not fail."))


def check_unit_override(home: Path) -> CheckOutcome:
    """Does a drop-in of the person's replace the command of an engine unit?

    It wins over whatever the engine writes, so a stopgap made while a unit was broken keeps the machine on the
    old command for good. It is theirs: it is named, never touched.
    """
    unit_dir = home / ".config" / "systemd" / "user"
    found = [
        path
        for unit in UNITS
        for path in sorted((unit_dir / f"{unit}.d").glob("*.conf"))
        if re.search(r"^\s*ExecStart\s*=", path.read_text(encoding="utf-8", errors="replace"), re.M)
    ]
    if found:
        return CheckOutcome(
            id=_OVERRIDE_CHECK, severity=Severity.WARN,
            message=t("A drop-in replaces the command of an engine unit and is no longer needed, remove it: {paths}",
                      paths=", ".join(str(path) for path in found)),
            action=t("Delete the file, then run 'systemctl --user daemon-reload'."))
    return CheckOutcome(id=_OVERRIDE_CHECK, severity=Severity.OK,
                        message=t("No drop-in replaces the command of an engine unit."))
