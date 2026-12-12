"""The opt-in nightly timer: the two units on Linux, the task on Windows, and taking them away.

One job: turn the night pass on or off with the mechanics the engine already uses for the
guard — systemd user units on Linux, a hidden scheduled task on Windows — and say plainly
when this platform has no scheduler to offer. Nothing here runs unless a person asks.
"""
from __future__ import annotations

import sys
from pathlib import Path

from nexgen_core import scheduler
from nexgen_core.i18n import t

SERVICE = "nexgen-nightly.service"
TIMER = "nexgen-nightly.timer"
TASK = "KnowledgeVault Agent Nightly"
WRAPPER = "start-agent-nightly-hidden.vbs"
AT = "04:00"
MODE = "nightly run"


def _shim(home: Path) -> str | None:
    """The installed launcher the timer may arm against; None before `nexgen init` wrote one."""
    if (home / ".local" / "bin" / "nexgen").exists():
        return "%h/.local/bin/nexgen nightly run"
    if (home / ".local" / "bin" / "agent-sync").exists():
        return "%h/.local/bin/agent-sync nightly run"
    return None


def service_content(home: Path, engine_root: Path, vault_data: Path, vault: Path) -> str:
    """The oneshot that runs the night pass, with the same paths a guard unit declares."""
    lines = [
        "[Unit]",
        "Description=Nightly agent CLI and Orca server updates, then a Dreaming proposal",
        "OnFailure=agent-alert@%n.service",
        "",
        "[Service]",
        "Type=oneshot",
        "TimeoutStartSec=2h",
        scheduler._systemd_env_line("AGENT_ENGINE_ROOT", str(engine_root)),
    ]
    if vault_data.resolve() != vault.resolve():
        lines.append(scheduler._systemd_env_line("AGENT_VAULT_DATA", str(vault_data)))
    lines.append(scheduler._systemd_env_line("PATH", scheduler._scheduler_path(home)))
    lines.append(f"ExecStart={_shim(home)}")
    return "\n".join(lines) + "\n"


def timer_content() -> str:
    return (
        "[Unit]\n"
        "Description=Nightly agent CLI and Orca server updates at 04:00 local time\n"
        "\n"
        "[Timer]\n"
        f"OnCalendar=*-*-* {AT}:00\n"
        "RandomizedDelaySec=600\n"
        "Persistent=false\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def _linux_enable(home: Path, engine_root: Path, vault_data: Path, vault: Path, log) -> tuple[bool, str]:
    if _shim(home) is None:
        message = t("The night pass was not scheduled: the 'nexgen' launcher is not under ~/.local/bin yet. "
                    "Run 'nexgen init', then 'nexgen nightly on'.")
        log(message)
        return False, message
    unit_dir = home / ".config" / "systemd" / "user"
    changed = False
    for path, content in ((unit_dir / SERVICE, service_content(home, engine_root, vault_data, vault)),
                          (unit_dir / TIMER, timer_content())):
        if scheduler._write_if_different(path, content):
            changed = True
    systemctl = scheduler._resolve_cmd("systemctl")
    if not systemctl:
        message = t("The nightly units were written, but systemctl is not available: the timer is not running.")
        log(message)
        return False, message
    if changed:
        scheduler._run_external([systemctl, "--user", "daemon-reload"], timeout=30)
    done = scheduler._run_external([systemctl, "--user", "enable", "--now", TIMER], timeout=30)
    if done.returncode != 0:
        message = t("The nightly timer could not start: {reason}", reason=(done.stderr or done.stdout).strip())
        log(message)
        return False, message
    return True, t("The night pass runs at 04:00 local time.")


def _windows_enable(home: Path, engine_root: Path, vault_data: Path, vault: Path, log) -> tuple[bool, str]:
    script = scheduler._scheduled_task_shim(home, log)
    if script is None:
        return False, t("The night pass was not scheduled: the Windows launcher does not exist yet.")
    wrapper = home / ".local" / "state" / WRAPPER
    scheduler._install_wrapper(
        wrapper,
        scheduler._render_wrapper(script_path=script, engine_root=engine_root, vault_data=vault_data,
                                  vault=vault, branch="", mode=MODE),
        log=log, label="nightly wrapper updated",
    )
    if scheduler._scheduled_task_invokes_wrapper(TASK, wrapper):
        return True, t("The night pass is already scheduled at 04:00 local time.")
    done = scheduler._run_external(
        ["schtasks.exe", "/Create", "/TN", TASK, "/SC", "DAILY", "/ST", AT,
         "/TR", f'wscript.exe "{wrapper}"', "/F"], timeout=60)
    if done.returncode != 0:
        message = t("The nightly task could not be created: {reason}",
                    reason=(done.stdout or done.stderr).strip())
        log(message)
        return False, message
    return True, t("The night pass runs at 04:00 local time.")


def enable(*, home: Path, engine_root: Path, vault_data: Path, vault: Path, log=print) -> tuple[bool, str]:
    """Install and arm the night pass. True only when the scheduler really accepted it."""
    if scheduler._host_mutations_disabled():
        return True, t("Host changes are disabled: the nightly schedule was not touched.")
    if sys.platform.startswith("linux"):
        return _linux_enable(home, engine_root, vault_data, vault, log)
    if sys.platform == "win32":
        return _windows_enable(home, engine_root, vault_data, vault, log)
    return False, t("A nightly schedule is installed on Linux and Windows only. On this computer, run "
                    "'nexgen nightly run' from your own scheduler.")


def _linux_disable(home: Path, log) -> tuple[bool, str]:
    systemctl = scheduler._resolve_cmd("systemctl")
    if systemctl:
        scheduler._run_external([systemctl, "--user", "disable", "--now", TIMER], timeout=30)
    unit_dir = home / ".config" / "systemd" / "user"
    removed = False
    for path in (unit_dir / TIMER, unit_dir / SERVICE):
        try:
            path.unlink()
            removed = True
        except OSError:  # nexgen: allow reason="a unit that was never installed is already off"
            continue
    if removed and systemctl:
        scheduler._run_external([systemctl, "--user", "daemon-reload"], timeout=30)
    return True, t("The night pass is off.")


def _windows_disable(home: Path, log) -> tuple[bool, str]:
    scheduler._delete_scheduled_task(TASK)
    try:
        (home / ".local" / "state" / WRAPPER).unlink()
    except OSError:  # nexgen: allow reason="a wrapper that was never written is already gone"
        pass
    return True, t("The night pass is off.")


def disable(*, home: Path, log=print) -> tuple[bool, str]:
    """Stop the night pass and remove what this engine generated. The record of past runs stays."""
    if scheduler._host_mutations_disabled():
        return True, t("Host changes are disabled: the nightly schedule was not touched.")
    if sys.platform.startswith("linux"):
        return _linux_disable(home, log)
    if sys.platform == "win32":
        return _windows_disable(home, log)
    return False, t("A nightly schedule is installed on Linux and Windows only: there is none to remove here.")


def armed(home: Path) -> bool | None:
    """Whether the scheduler reports the night pass armed; None when it cannot be asked."""
    if sys.platform.startswith("linux"):
        systemctl = scheduler._resolve_cmd("systemctl")
        if not systemctl:
            return None
        done = scheduler._run_external([systemctl, "--user", "is-enabled", TIMER], timeout=15)
        return done.returncode == 0
    if sys.platform == "win32":
        done = scheduler._run_external(["schtasks.exe", "/Query", "/TN", TASK], timeout=15)
        return done.returncode == 0
    return None
