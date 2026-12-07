"""Self-alignment scheduler for NeXgen Engine v2.

Ports into the package the startup self-alignment cycle that the release
installed via agent_sync.py:
- Linux: systemd user units (agent-sync.service/.timer, agent-heartbeat,
  agent-alert@) enabled with `systemctl --user enable --now`.
- Windows: scheduled task via schtasks.exe with a hidden VBS wrapper.

Rules:
1. Respects NEXGEN_DISABLE_HOST_MUTATIONS: sandbox tests and dry runs never
   touch system state (Task Scheduler, systemd).
2. Never arms a timer against a missing command (~/.local/bin/agent-sync).
3. The generated content depends on the real paths (engine_root, vault_data):
   each unit file is rewritten only if it changes (write_if_different).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from nexgen_core import scheduler_path
from nexgen_core.files import prune_backups
from nexgen_core.i18n import t
from nexgen_core.retired_update_check import remove_update_check_files
from nexgen_core.scheduler_startup import _install_startup_fallback, remove_startup_fallback
from nexgen_core.scheduler_templates import (
    _SYSTEMD_TIMER, _SYSTEMD_HEARTBEAT_TIMER, _SYSTEMD_ALERT_TEMPLATE, _VBS_TEMPLATE, task_is_hidden,
)

IS_WINDOWS = sys.platform == "win32"
HOST_MUTATIONS_DISABLED_ENV = "NEXGEN_DISABLE_HOST_MUTATIONS"

# systemd turns the start timeout off for Type=oneshot unless it is set, so a
# wedged run was never killed: it kept the host lock, and every later cycle
# found the lock busy and exited 0 without doing anything. The guard's limit
# stays under its 30-minute interval so two cycles can never overlap; the
# heartbeat is longer because it also carries the unattended upgrade.
GUARD_TIMEOUT_START = "25min"
HEARTBEAT_TIMEOUT_START = "40min"



def _systemd_env_line(key: str, value: str) -> str:
    """Quotes the whole assignment per systemd.syntax(7): a path with a space
    (e.g. '/opt/agents/nexgen engine') must not silently truncate the var."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'Environment="{key}={escaped}"'


#: What the guard and its children launch by name. Their directories join the
#: unit's PATH even when they live outside the standard ones (nvm, volta,
#: ~/.opencode, a Homebrew prefix).
_GUARD_TOOLS = ("git", "node", "npx", "uv", "gh", "claude", "codex", "agy", "opencode")


def _tool_dirs() -> list[str]:
    return [str(Path(found).parent) for tool in _GUARD_TOOLS if (found := shutil.which(tool))]


def _unit_path_entries(home: Path) -> list[str]:
    """The PATH directories the installed units already declare, in order."""
    entries: list[str] = []
    for name in ("agent-sync.service", "agent-heartbeat.service"):
        try:
            text = (home / ".config" / "systemd" / "user" / name).read_text(encoding="utf-8")
        except OSError:
            continue
        match = re.search(r'^Environment="PATH=((?:[^"\\]|\\.)*)"', text, re.M)
        if match:
            # Undo _systemd_env_line's escaping, or every read would double
            # the backslashes of a path that has them and the unit would
            # never stop changing.
            value = re.sub(r"\\(.)", r"\1", match.group(1))
            entries.extend(value.split(os.pathsep))
    return entries


def _scheduler_path(home: Path) -> str:
    """The PATH a unit declares, assembled by `scheduler_path.compose`.

    What the installed units already declare stays, in its order, and the
    directories of the tools this shell can see are only ever added: a shell
    that cannot see nvm therefore never takes `node` away from the guard, and
    two shells converge on one unit instead of rewriting it against each other.
    nvm's default Node is the one exception, and `scheduler_path` explains it.
    """
    return scheduler_path.compose(home, _unit_path_entries(home), _tool_dirs(), sys.executable)


def _guard_shim(home: Path) -> str:
    """The command the timers invoke: whichever launcher actually exists.

    `agent-sync` is the historical name, `nexgen` the current one. Hardcoding
    the legacy name arms timers against a command a cleanup may delete.
    """
    if (home / ".local" / "bin" / "nexgen").exists():
        return "%h/.local/bin/nexgen guard"
    return "%h/.local/bin/agent-sync guard"


def _heartbeat_shim(home: Path) -> str:
    if (home / ".local" / "bin" / "nexgen").exists():
        return "%h/.local/bin/nexgen heartbeat"
    return "%h/.local/bin/agent-sync heartbeat"


def _exec_start(unit: Path) -> str | None:
    """The command a unit file names, None when there is no unit to read."""
    try:
        found = re.search(r"^ExecStart=(.*)$", unit.read_text(encoding="utf-8"), re.M)
    except OSError:  # nexgen: allow reason="a unit that was never installed names no command"
        return None
    return found.group(1) if found else None


def _systemd_service_content(home: Path, engine_root: Path, vault_data: Path, vault: Path) -> str:
    lines = [
        "[Unit]",
        "Description=KnowledgeVault agent sync guard (pull + apply + healthcheck, no publish)",
        "OnFailure=agent-alert@%n.service",
        "",
        "[Service]",
        "Type=oneshot",
        f"TimeoutStartSec={GUARD_TIMEOUT_START}",
    ]
    # The root the engine resolved for this machine, always: leaving it out let
    # the guard fall back to a default that named another directory, and every
    # cycle then rewrote configuration with paths that do not exist.
    lines.append(_systemd_env_line("AGENT_ENGINE_ROOT", str(engine_root)))
    if vault_data.resolve() != vault.resolve():
        lines.append(_systemd_env_line("AGENT_VAULT_DATA", str(vault_data)))
    lines.append(_systemd_env_line("PATH", _scheduler_path(home)))
    lines.append(f"ExecStart={_guard_shim(home)}")
    return "\n".join(lines) + "\n"


def _systemd_heartbeat_content(home: Path, engine_root: Path, vault_data: Path, vault: Path) -> str:
    lines = [
        "[Unit]",
        "Description=Liveness beat, third-party pin scan and released-upgrade uptake",
        "",
        "[Service]",
        "Type=oneshot",
        f"TimeoutStartSec={HEARTBEAT_TIMEOUT_START}",
    ]
    lines.append(_systemd_env_line("AGENT_ENGINE_ROOT", str(engine_root)))
    if vault_data.resolve() != vault.resolve():
        lines.append(_systemd_env_line("AGENT_VAULT_DATA", str(vault_data)))
    lines.append(_systemd_env_line("PATH", _scheduler_path(home)))
    lines.append(f"ExecStart={_heartbeat_shim(home)}")
    return "\n".join(lines) + "\n"


def _run_external(args: Sequence[str], *, timeout: int = 30) -> subprocess.CompletedProcess:
    from nexgen_core.processes import no_window_kwargs

    try:
        return subprocess.run(list(args), timeout=timeout, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, **no_window_kwargs())
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", "replace")
        return subprocess.CompletedProcess(list(args), 1, stdout, f"timed out after {timeout}s")
    except OSError as exc:  # nexgen: allow reason="a command the OS refuses to start is a failed command, not a crash: schtasks with an ONLOGON trigger answers Access denied before it runs, and that exception ended the whole sync on 2026-11-29"
        return subprocess.CompletedProcess(list(args), 1, "", f"{type(exc).__name__}: {exc}")


def _atomic_write_text(path: Path, content: str) -> None:
    from nexgen_core.files import atomic_write_text

    atomic_write_text(path, content)


def _write_if_different(path: Path, content: str) -> bool:
    from nexgen_core.files import write_text_if_changed

    if path.is_symlink():
        try:
            target = path.resolve(strict=True)
        except OSError as exc:
            raise OSError(f"refusing to write through a broken symlink at {path}: {exc}") from exc
        # A managed symlink farm points elsewhere on purpose: write through
        # the link instead of replacing it with a regular file.
        path = target
    # Units are rewritten whenever their content changes; without a rotation
    # every change leaves another backup behind. Keep the last three, the
    # same policy the MCP renderer uses.
    return write_text_if_changed(path, content, keep=3)


def _resolve_cmd(name: str) -> str | None:
    candidates = {"python3": ["python3", "py"], "npx": ["npx", "npx.cmd"]}.get(name, [name])
    for c in candidates:
        p = shutil.which(c)
        if p:
            return p
    return None


def host_mutations_disabled() -> bool:
    """True under NEXGEN_DISABLE_HOST_MUTATIONS: sandboxes, tests and dry runs."""
    value = os.environ.get(HOST_MUTATIONS_DISABLED_ENV, "").strip().lower()
    return value in {"1", "true", "yes", "on"}


_host_mutations_disabled = host_mutations_disabled  # the name this module's callers used


def install_systemd_units(
    *,
    home: Path,
    engine_root: Path,
    vault_data: Path,
    vault: Path,
    log: Callable[[str], None] = print,
) -> bool:
    """Writes and enables the guard cycle's systemd user units."""
    if _host_mutations_disabled():
        return True
    if not (home / ".local" / "bin" / "agent-sync").exists() and not (home / ".local" / "bin" / "nexgen").exists():
        warning = t(
            "The 'nexgen' command is not under ~/.local/bin yet, so the recurring check is not scheduled "
            "(timer not armed). Run 'nexgen init' to install it; the next run tries again."
        )
        log(warning)
        print(warning, file=sys.stderr)
        return False

    unit_dir = home / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True, exist_ok=True)
    changed = False
    healthy = True
    command_before = _exec_start(unit_dir / "agent-sync.service")
    for path, content, label in (
        (unit_dir / "agent-sync.service", _systemd_service_content(home, engine_root, vault_data, vault), "agent-sync.service set"),
        (unit_dir / "agent-sync.timer", _SYSTEMD_TIMER, "agent-sync.timer updated"),
        (unit_dir / "agent-alert@.service", _SYSTEMD_ALERT_TEMPLATE, "agent-alert@.service installed"),
        (unit_dir / "agent-heartbeat.service", _systemd_heartbeat_content(home, engine_root, vault_data, vault), "agent-heartbeat.service installed"),
        (unit_dir / "agent-heartbeat.timer", _SYSTEMD_HEARTBEAT_TIMER, "agent-heartbeat.timer installed"),
    ):
        if _write_if_different(path, content):
            changed = True
            log(f"systemd: {label}")

    systemctl = _resolve_cmd("systemctl")
    if not systemctl:
        log("systemd: systemctl not found — files written but the timers are NOT enabled")
        return False
    if changed:
        r = _run_external([systemctl, "--user", "daemon-reload"], timeout=30)
        if r.returncode != 0:
            log(f"systemd: user daemon-reload failed: {(r.stderr or r.stdout).strip()}")
            healthy = False
    if command_before not in (None, _exec_start(unit_dir / "agent-sync.service")):
        # The failed state belongs to the command just replaced: kept, the doctor after an update would count a
        # failure the update repaired, and undo it. Nothing to do when systemd refuses.
        _run_external([systemctl, "--user", "reset-failed", "agent-sync.service"], timeout=30)
    r = _run_external([systemctl, "--user", "enable", "--now", "agent-sync.timer", "agent-heartbeat.timer"], timeout=30)
    if r.returncode != 0:
        log(t(
            "The recurring check could not start: {reason}. On a machine without a screen, run "
            "'loginctl enable-linger $USER', then 'nexgen sync'.",
            reason=(r.stderr or r.stdout).strip(),
        ))
        healthy = False
    return healthy


def _scheduled_task_invokes_wrapper(task_name: str, wrapper_path: Path) -> bool:
    r = _run_external(["schtasks.exe", "/Query", "/TN", task_name, "/XML"], timeout=30)
    if r.returncode != 0:
        return False
    return str(wrapper_path) in r.stdout and task_is_hidden(r.stdout)


#: The logon task 3.4.0 installed to look for updates; its wrapper now starts a
#: stub that does nothing, so both are debris a sync removes when it finds them.
LEGACY_UPDATE_CHECK_TASK = "NeXgen Engine Update Check"
LEGACY_UPDATE_CHECK_WRAPPER = "nexgen-update-check-hidden.vbs"
LEGACY_CHROME_TASK = "NeXgen Agent Chrome"  # the on-demand task the retired agent-chrome created


def _delete_scheduled_task(task_name: str) -> bool:
    """Deletes one task when it is there, and says whether it was. The whole
    command is behind this function so a test can replace it and never run
    schtasks against the real Task Scheduler."""
    query = _run_external(["schtasks.exe", "/Query", "/TN", task_name], timeout=30)
    if query.returncode != 0:
        return False
    deleted = _run_external(["schtasks.exe", "/Delete", "/TN", task_name, "/F"], timeout=30)
    return deleted.returncode == 0


def _neutralise_refused_task(wrapper: Path, log: Callable[[str], None]) -> None:
    """The task cannot be deleted without an administrator: switch it off if Windows allows, and leave it a
    script that does nothing, because wscript shows an error box at sign-in for a missing one. Said once.
    """
    _run_external(["schtasks.exe", "/Change", "/TN", LEGACY_UPDATE_CHECK_TASK, "/DISABLE"], timeout=30)
    stub = "' retired by NeXgen Engine: this does nothing\n"
    if wrapper.is_file() and wrapper.read_text(encoding="utf-8", errors="replace") == stub:
        return
    wrapper.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(wrapper, stub)
    log(f"scheduled-task: Windows refused to delete the retired '{LEGACY_UPDATE_CHECK_TASK}' task; from an "
        f'administrator terminal run: schtasks /Delete /TN "{LEGACY_UPDATE_CHECK_TASK}" /F')


def _remove_legacy_update_check(home: Path, log: Callable[[str], None]) -> None:
    """Drops the retired update-check task and the VBS it launched, and the retired Chrome task, if any is here."""
    if _delete_scheduled_task(LEGACY_CHROME_TASK):
        log(f"scheduled-task: removed the retired '{LEGACY_CHROME_TASK}' task")
    removed_task = _delete_scheduled_task(LEGACY_UPDATE_CHECK_TASK)
    wrapper = home / ".local" / "state" / LEGACY_UPDATE_CHECK_WRAPPER
    if not removed_task and _run_external(["schtasks.exe", "/Query", "/TN", LEGACY_UPDATE_CHECK_TASK]).returncode == 0:
        _neutralise_refused_task(wrapper, log)
        return
    if wrapper.is_file() or wrapper.is_symlink():
        try:
            wrapper.unlink()
            removed_task = True
            log(f"scheduled-task: removed the retired update-check wrapper {wrapper.name}")
        except OSError as exc:  # nexgen: allow reason="a wrapper the system holds open is retried on the next cycle and never blocks the install"
            log(f"scheduled-task: cannot remove the retired update-check wrapper ({type(exc).__name__})")
    if removed_task:
        log(f"scheduled-task: removed the retired '{LEGACY_UPDATE_CHECK_TASK}' task")


def _render_wrapper(
    *,
    script_path: Path,
    engine_root: Path,
    vault_data: Path,
    vault: Path,
    branch: str,
    mode: str,
) -> str:
    """Renders the hidden VBS wrapper without touching the filesystem."""

    def vbs_string(value: Path | str) -> str:
        return str(value).replace('"', '""')

    return _VBS_TEMPLATE.format(
        script=vbs_string(script_path),
        engine_root=vbs_string(engine_root),
        vault_data=vbs_string(vault_data),
        vault=vbs_string(vault),
        branch=vbs_string(branch),
        mode=mode,
    )


def _install_wrapper(
    path: Path,
    content: str,
    *,
    log: Callable[[str], None] = print,
    label: str = "hidden wrapper updated",
) -> bool:
    """Writes one wrapper file, logging only when it changed.

    A wrapper is generated text with nothing of the person's in it: no copy of it is
    kept, and the ones earlier cycles piled up beside it are removed.
    """
    changed = _write_if_different(path, content)
    prune_backups(path)
    if changed:
        log(f"scheduled-task: {label}")
    return changed


def _scheduled_task_shim(home: Path, log: Callable[[str], None]) -> Path | None:
    """Find the existing launcher or report why no task can be installed."""
    # The shim `install_shims` wrote earlier in the cycle: current launcher
    # name first, the historical alias as fallback.
    script_path = home / ".local" / "bin" / "nexgen.cmd"
    if not script_path.is_file():
        script_path = home / ".local" / "bin" / "agent-sync.cmd"
    if not script_path.is_file():
        warning = t(
            "The scheduled task was not installed: {path} does not exist yet. "
            "Run 'nexgen init' to create it; the next run tries again.",
            path=script_path,
        )
        log(warning)
        print(warning, file=sys.stderr)
        return None

    return script_path


def _install_heartbeat_task(
    log_dir: Path, script_path: Path, engine_root: Path, vault_data: Path,
    vault: Path, branch: str, log: Callable[[str], None],
) -> bool:
    """Install the heartbeat wrapper and hourly task."""
    beat_path = log_dir / "start-agent-heartbeat-hidden.vbs"
    _install_wrapper(
        beat_path,
        _render_wrapper(
            script_path=script_path,
            engine_root=engine_root,
            vault_data=vault_data,
            vault=vault,
            branch=branch,
            mode="heartbeat",
        ),
        log=log,
        label="heartbeat wrapper updated",
    )
    beat_task = "KnowledgeVault Agent Heartbeat"
    heartbeat_ok = True
    if not _scheduled_task_invokes_wrapper(beat_task, beat_path):
        r = _run_external(
            ["schtasks.exe", "/Create", "/TN", beat_task, "/SC", "HOURLY", "/TR", f'wscript.exe "{beat_path}"', "/F"],
            timeout=60,
        )
        if r.returncode == 0:
            log(f"scheduled-task: '{beat_task}' installed via schtasks.exe")
        else:
            log(f"scheduled-task: heartbeat task failed ({r.stdout}{r.stderr}) — hourly beat will not run")
            heartbeat_ok = False

    return heartbeat_ok


def _install_logon_task(
    task_name: str, wrapper_path: Path, logon_marker: Path, _content_hash: str,
    _previous_hash: str, logon: list[str], content: str, heartbeat_ok: bool,
    log: Callable[[str], None],
) -> bool:
    """Install the logon task or its startup fallback, never both."""
    startup_dir = os.environ.get("APPDATA")
    if _scheduled_task_invokes_wrapper(f"{task_name} Logon", wrapper_path):
        if startup_dir:
            remove_startup_fallback(Path(startup_dir), log)
        log(f"scheduled-task: '{task_name} Logon' already active; no rewrite")
        _atomic_write_text(logon_marker, _content_hash)
        return heartbeat_ok
    if _previous_hash != _content_hash:
        r = _run_external(logon, timeout=60)
        if r.returncode == 0:
            _atomic_write_text(logon_marker, _content_hash)
            log(f"scheduled-task: '{task_name} Logon' installed via schtasks.exe")
            if startup_dir:
                remove_startup_fallback(Path(startup_dir), log)
            return heartbeat_ok
        # No marker on failure: the next cycle must retry instead of
        # concluding "failed previously; not retrying" over a stale hash.
        log(f"scheduled-task: logon trigger failed ({r.stdout}{r.stderr}); falling back to the Startup folder. "
            "An ONLOGON task needs an administrator: from an elevated terminal, run 'nexgen sync' once.")
    else:
        log(f"scheduled-task: '{task_name} Logon' failed previously; not retrying (wrapper unchanged)")

    if startup_dir:
        _install_startup_fallback(Path(startup_dir), content, heartbeat_ok, log)
        return heartbeat_ok
    log("scheduled-task: no logon coverage (schtasks denied and APPDATA unset)")
    return False



def install_scheduled_task(
    *,
    home: Path,
    engine_root: Path,
    vault_data: Path,
    vault: Path,
    branch: str,
    log: Callable[[str], None] = print,
) -> bool:
    """Creates/updates the Windows scheduled tasks (guard every 30 min + hourly heartbeat)."""
    if _host_mutations_disabled():
        return True
    _remove_legacy_update_check(home, log)
    task_name = "KnowledgeVault Agent Sync"
    script_path = _scheduled_task_shim(home, log)
    if script_path is None:
        return False

    log_dir = home / ".local" / "state"
    log_dir.mkdir(parents=True, exist_ok=True)
    wrapper_path = log_dir / "start-agent-sync-hidden.vbs"

    content = _render_wrapper(
        script_path=script_path,
        engine_root=engine_root,
        vault_data=vault_data,
        vault=vault,
        branch=branch,
        mode="guard",
    )
    _install_wrapper(wrapper_path, content, log=log, label="hidden wrapper updated")

    heartbeat_ok = _install_heartbeat_task(
        log_dir, script_path, engine_root, vault_data, vault, branch, log
    )

    run_cmd = f'wscript.exe "{wrapper_path}"'
    every30 = ["schtasks.exe", "/Create", "/TN", task_name, "/SC", "MINUTE", "/MO", "30", "/TR", run_cmd, "/F"]
    logon = ["schtasks.exe", "/Create", "/TN", f"{task_name} Logon", "/SC", "ONLOGON", "/TR", run_cmd, "/F"]
    logon_marker = log_dir / "scheduled-task-logon-attempt"
    _content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    _previous_hash = logon_marker.read_text(encoding="utf-8").strip() if logon_marker.exists() else ""

    if _scheduled_task_invokes_wrapper(task_name, wrapper_path):
        log(f"scheduled-task: '{task_name}' already active on {wrapper_path.name}; no rewrite")
    else:
        r = _run_external(every30, timeout=60)
        if r.returncode != 0:
            log(f"scheduled-task: schtasks.exe failed for '{task_name}': {r.stdout}{r.stderr}")
            return False
        log(f"scheduled-task: '{task_name}' installed via schtasks.exe")

    return _install_logon_task(
        task_name, wrapper_path, logon_marker, _content_hash, _previous_hash,
        logon, content, heartbeat_ok, log,
    )


def install_scheduler(
    *,
    home: Path,
    engine_root: Path,
    vault_data: Path,
    vault: Path,
    branch: str = "main",
    log: Callable[[str], None] = print,
) -> bool:
    """Cross-platform dispatcher: systemd on POSIX, scheduled task on Windows."""
    systemctl = None if IS_WINDOWS or _host_mutations_disabled() else _resolve_cmd("systemctl")
    remove_update_check_files(home, log, systemctl, _run_external)
    if IS_WINDOWS:
        return install_scheduled_task(
            home=home, engine_root=engine_root, vault_data=vault_data, vault=vault, branch=branch, log=log
        )
    return install_systemd_units(home=home, engine_root=engine_root, vault_data=vault_data, vault=vault, log=log)
