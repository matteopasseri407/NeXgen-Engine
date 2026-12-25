"""Checks of what makes the engine run at all: the timers that start the guard, and the commands that start the engine."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs
from nexgen_core.report import CheckOutcome, Severity

TIMERS = ("agent-sync.timer", "agent-heartbeat.timer")
#: The units whose `AGENT_ENGINE_ROOT` decides which checkout every cycle reads.
UNITS = ("agent-sync.service", "agent-heartbeat.service")
_LAUNCHER_MARKER = "NeXgen Engine"
#: The path a launcher falls back to: `NEXGEN_ENTRY="..."` in the POSIX one, `set "NEXGEN_ENTRY=..."` in the Windows one.
_ENTRY_LINE = re.compile(r'^(?:set ")?NEXGEN_ENTRY=?"?([^"\r\n]+)"', re.MULTILINE)
#: The engine folder a unit declares, in the quoting `scheduler._systemd_env_line` writes.
_ENGINE_ROOT_LINE = re.compile(r'^Environment="AGENT_ENGINE_ROOT=((?:[^"\\]|\\.)*)"', re.MULTILINE)


def _systemctl(args: list[str]) -> tuple[int, str]:
    """One `systemctl --user` call: its exit code and what it said, stderr included on failure.

    The stderr matters: "Failed to connect to bus" is the difference between a machine with no
    timers and a process that cannot see the user's manager at all, and only the second one is
    not a failure.
    """
    try:
        proc = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=15, check=False, **no_window_kwargs())
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    detail = (proc.stdout or "").strip()
    if proc.returncode != 0 and not detail:
        # Only a bus failure is worth keeping: it is the one that means "this process cannot
        # see the user's manager". A missing unit's own stderr would replace the short
        # "not found" the message shows, with a line nobody needs.
        error = (proc.stderr or "").strip()
        detail = error if _user_bus_unreachable(error) else ""
    return proc.returncode, detail


#: What systemd prints when this process cannot reach the user's manager at all, as opposed to a
#: unit that is genuinely missing or stopped. The doctor is often started by an agent or a service
#: without `XDG_RUNTIME_DIR`: that is not evidence the machine is untended.
_USER_BUS_MARKERS = ("failed to connect to bus", "no medium found", "xdg_runtime_dir", "connection refused")


def _user_bus_unreachable(detail: str) -> bool:
    """Whether a failed `systemctl --user` call failed because there is no user bus here."""
    lowered = detail.casefold()
    return any(marker in lowered for marker in _USER_BUS_MARKERS)


def check_timers_armed() -> CheckOutcome:
    """Are the timers that start the guard and the heartbeat enabled and counting down?

    Everything else the engine promises (drift repaired, a stale guard noticed, an update applied)
    depends on these two. If they are written but not enabled, or enabled but stopped, nothing fails
    loudly: the machine simply stops being tended, and the heartbeat that would say so is one of the
    two timers that are off.
    """
    from nexgen_core.scheduler import host_mutations_disabled

    if not sys.platform.startswith("linux"):
        return CheckOutcome(id="host.timers", severity=Severity.SKIPPED,
                            message=t("Scheduled-task state is checked on Linux/systemd only; not checked here."))
    if host_mutations_disabled() or shutil.which("systemctl") is None:
        return CheckOutcome(id="host.timers", severity=Severity.SKIPPED,
                            message=t("systemd is not available here (or host changes are disabled): the timers were not checked."))
    problems: list[str] = []
    for unit in TIMERS:
        enabled_rc, enabled = _systemctl(["is-enabled", unit])
        active_rc, active = _systemctl(["is-active", unit])
        if enabled_rc != 0 and _user_bus_unreachable(enabled):
            return CheckOutcome(
                id="host.timers", severity=Severity.UNDETERMINED,
                message=t("The user's systemd bus is not reachable from this process, so the guard's timers were not checked."),
                action=t("Run the doctor as the user who owns the timers, with XDG_RUNTIME_DIR set "
                         "(for example: XDG_RUNTIME_DIR=/run/user/$(id -u) nexgen doctor)."),
            )
        if active_rc != 0 and _user_bus_unreachable(active):
            return CheckOutcome(
                id="host.timers", severity=Severity.UNDETERMINED,
                message=t("The user's systemd bus is not reachable from this process, so the guard's timers were not checked."),
                action=t("Run the doctor as the user who owns the timers, with XDG_RUNTIME_DIR set "
                         "(for example: XDG_RUNTIME_DIR=/run/user/$(id -u) nexgen doctor)."),
            )
        if enabled_rc != 0 or active_rc != 0:
            problems.append(f"{unit} ({enabled or 'not found'}/{active or 'not found'})")
    if problems:
        return CheckOutcome(
            id="host.timers",
            severity=Severity.BROKEN,
            message=t("The guard's timers are not running, so nothing tends this machine: {units}", units=", ".join(problems)),
            action=t("Run 'nexgen guard' once to write and enable them. On a machine with no login session, also: loginctl enable-linger $USER."),
        )
    return CheckOutcome(id="host.timers", severity=Severity.OK, message=t("The guard and heartbeat timers are enabled and running"))


def check_unit_engine_root(home: Path) -> CheckOutcome:
    """Does every guard unit point at an engine folder that still exists?

    The unit keeps the path of the checkout it was written for. If that checkout moved
    or was deleted, every cycle starts a Python that cannot find the engine, and the
    timer that would repair it is started by the same command. The guard only notices
    when a person reads the last cycle, so the doctor says it here instead.
    """
    if not sys.platform.startswith("linux"):
        return CheckOutcome(id="host.unit_engine_root", severity=Severity.SKIPPED,
                            message=t("The units' engine folder is checked on Linux/systemd only; not checked here."))
    missing: list[str] = []
    declared = False
    for name in UNITS:
        text = _unit_text(home, name)
        if text is None:
            continue
        match = _ENGINE_ROOT_LINE.search(text)
        if not match:
            continue
        declared = True
        value = re.sub(r"\\(.)", r"\1", match.group(1))
        if not Path(value).is_dir():
            missing.append(f"{name} -> {value}")
    if not declared:
        # No unit at all: there is nothing this check applies to (the timer check owns that question).
        present = any((home / ".config" / "systemd" / "user" / name).exists() for name in UNITS)
        return CheckOutcome(
            id="host.unit_engine_root", severity=Severity.UNDETERMINED if present else Severity.SKIPPED,
            message=t("No guard unit declares an engine folder here: nothing was checked."))
    if missing:
        return CheckOutcome(
            id="host.unit_engine_root", severity=Severity.BROKEN,
            message=t("The guard units name an engine folder that no longer exists: {units}",
                      units="; ".join(missing)),
            action=t("Run 'nexgen sync' again so the units are rewritten."),
        )
    return CheckOutcome(id="host.unit_engine_root", severity=Severity.OK,
                        message=t("Every guard unit names an engine folder that exists"))


def _unit_text(home: Path, name: str) -> str | None:
    """One unit file as text, or None when it is not there."""
    try:
        return (home / ".config" / "systemd" / "user" / name).read_text(encoding="utf-8")
    except OSError:  # nexgen: allow reason="a unit that was never installed has no engine folder to judge"
        return None


def _engine_launchers(bin_dir: Path) -> list[Path]:
    if not bin_dir.is_dir():
        return []
    found = []
    for path in sorted(bin_dir.iterdir()):
        if not path.is_file() or path.suffix not in ("", ".cmd"):
            continue
        try:
            head = path.read_text(encoding="utf-8", errors="replace")[:400]
        except OSError:
            continue
        if _LAUNCHER_MARKER in head and "auto-generated" in head:
            found.append(path)
    return found


def check_launchers(home: Path) -> CheckOutcome:
    """Does every command the engine generated point at an engine that is still there?

    A launcher keeps the path of the checkout it was written for. If the checkout moved or was deleted the
    command fails with Python's "can't open file", and the guard that would rewrite it is started by the
    same commands.
    """
    bin_dir = home / ".local" / "bin"
    launchers = _engine_launchers(bin_dir)
    if not launchers:
        return CheckOutcome(id="host.launchers", severity=Severity.UNDETERMINED,
                            message=t("No engine launchers found in {dir}; not checked.", dir=bin_dir))
    broken: list[str] = []
    for launcher in launchers:
        match = _ENTRY_LINE.search(launcher.read_text(encoding="utf-8", errors="replace"))
        entry = match and match.group(1).replace("%~dp0", f"{launcher.parent}{os.sep}")
        if entry and not Path(entry).is_file():
            broken.append(f"{launcher.name} -> {entry}")
    if broken:
        return CheckOutcome(
            id="host.launchers",
            severity=Severity.BROKEN,
            message=t("Some engine commands point at an engine that is no longer there: {commands}", commands="; ".join(broken[:5])),
            action=t("Run 'nexgen init' from the engine you want to use: it rewrites every launcher."),
        )
    return CheckOutcome(id="host.launchers", severity=Severity.OK,
                        message=t("Every engine command points at an engine that exists ({count} checked)", count=len(launchers)))

