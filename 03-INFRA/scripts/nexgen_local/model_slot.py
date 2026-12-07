"""The one local model this machine holds at a time: probe, start, stop and who is using it.

One job: make `status`, `use` and `stop` true. A 12 GB card holds one local model, and Orca does
not know it: two bots on two models would both load, and a bot whose server is down fails with a
connection error. So `use` runs under one exclusive lock per machine, stops whatever answers,
starts the model asked for detached from the terminal, waits for its health address and marks it
"in use" for a few minutes. No queue, no waiting: whoever is refused tries again later.

Commands are always lists of arguments, never a string handed to a shell, and nothing here reads
stdin. State lives under the lane's state directory, `models/`: `usage.json` (who is in use and
until when), `started.json` (the processes this module started, so it can end them) and one log
per model. `status` only reads.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from filelock import FileLock
from filelock import Timeout as LockTimeout

from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs, windows_command_argv

from . import lock_check
from .config import lane_state_dir
from .models_config import ModelSpec

DEFAULT_MINUTES = 15
#: A refused `use` must not wait: a second command that finds the lock taken gives up after this.
LOCK_WAIT_SECONDS = 2.0
PROBE_SECONDS = 2.0
STOP_COMMAND_SECONDS = 60
STOP_WAIT_SECONDS = 30
LOG_TAIL_LINES = 15
EXIT_OK, EXIT_FAILED, EXIT_INVALID, EXIT_BUSY = 0, 1, 2, 3


@dataclass
class Outcome:
    """What a command did: the exit code and the JSON-ready payload."""

    code: int
    payload: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def failure(cls, code: int, error: str, message: str, **extra: Any) -> Outcome:
        return cls(code, {"ok": False, "error": error, "message": message, **extra})


def now() -> datetime:
    return datetime.now(timezone.utc)


def _dir() -> Path:
    return lane_state_dir() / "models"


# --- probing and process facts ----------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def probe(spec: ModelSpec) -> bool:
    """Whether the model's health address answers with a success, within a short limit."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(spec.health, timeout=PROBE_SECONDS) as reply:
            return 200 <= reply.status < 300
    except (OSError, ValueError):  # nexgen: allow reason="a server that does not answer is the fact being asked for"
        return False


def pid_alive(pid: int) -> bool:
    """Whether a process with this id exists (reaping it first if it is our own finished child)."""
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:  # nexgen: allow reason="not our child: it is checked with a signal next"
        pass
    try:
        os.kill(pid, 0)
    except OSError:  # nexgen: allow reason="no such process is the answer"
        return False
    return True


def kill_tree(pid: int) -> None:
    """End a process this module started, with the children it started in turn."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill.exe", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False, **no_window_kwargs(),
        )
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:  # nexgen: allow reason="a group already gone is what was wanted"
        pass


# --- the small state files --------------------------------------------------------------------------


def _read(name: str) -> dict:
    try:
        parsed = json.loads((_dir() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an absent or unreadable record is no record"
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _write(name: str, row: dict) -> None:
    path = _dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def _forget(name: str) -> None:
    (_dir() / name).unlink(missing_ok=True)


def _active_use(responding: set[str]) -> dict | None:
    """The model currently marked in use: unexpired, and still answering (a dead one holds nothing)."""
    row = _read("usage.json")
    try:
        until = datetime.fromisoformat(str(row.get("until")))
    except ValueError:  # nexgen: allow reason="an unreadable time cannot prove the model is still wanted"
        return None
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    if until <= now() or row.get("model") not in responding:
        return None
    return {"model": row["model"], "until": until.isoformat(timespec="seconds")}


def clock(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%H:%M")


# --- status -------------------------------------------------------------------------------------------


def answering(specs: list[ModelSpec]) -> list[str]:
    """Names of the models that answer, probed together: a closed port costs seconds on Windows."""
    with ThreadPoolExecutor(max_workers=len(specs)) as pool:
        answers = list(pool.map(probe, specs))
    return [spec.name for spec, answered in zip(specs, answers) if answered]


def problems(responding: list[str]) -> list[str]:
    if len(responding) < 2:
        return []
    return [t(
        "{names} answer at the same time, and the card holds one model: run `nexgen local use <name>` to keep one",
        names=", ".join(responding),
    )]


def status(specs: list[ModelSpec]) -> Outcome:
    """Read-only: which models answer, which one is in use and until when, and what is wrong.

`safe` is false when two answer together or one answers outside the lock; `running_together` and
`outside_the_lock` name them, and `problems` carries the sentence with the remedy."""
    responding = answering(specs)
    use = _active_use(set(responding))
    models = [
        {
            "name": spec.name, "responding": spec.name in responding,
            "in_use": bool(use and use["model"] == spec.name),
            "opencode_model": spec.opencode_model, "note": spec.note,
        }
        for spec in specs
    ]
    outside = lock_check.outside_the_lock(responding, use)
    together = responding if len(responding) > 1 else []
    return Outcome(EXIT_OK, {
        "ok": True, "models": models, "in_use": use,
        "safe": not outside and not together, "running_together": together, "outside_the_lock": outside,
        "problems": problems(responding) + lock_check.messages(outside),
    })


# --- stopping -----------------------------------------------------------------------------------------


def _wait_down(spec: ModelSpec, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while probe(spec):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.25)
    return True


def _run_stop_command(spec: ModelSpec) -> None:
    try:
        subprocess.run(
            windows_command_argv(list(spec.stop or ())), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=STOP_COMMAND_SECONDS, check=False, **no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):  # nexgen: allow reason="a stop that fails is judged by whether the model still answers"
        pass


def stop_model(spec: ModelSpec) -> str | None:
    """Stop a model that answers; None when it is down, else why it could not be stopped."""
    started = _read("started.json")
    pid = (started.get(spec.name) or {}).get("pid")
    if spec.stop is None and not pid:
        return t(
            "{name} answers but nexgen did not start it and it declares no `stop` command: stop it yourself",
            name=spec.name,
        )
    if spec.stop is not None:
        _run_stop_command(spec)
        if _wait_down(spec, STOP_WAIT_SECONDS):
            _drop_started(spec.name)
            return None
    if pid:
        kill_tree(int(pid))
    if _wait_down(spec, STOP_WAIT_SECONDS):
        _drop_started(spec.name)
        return None
    return t("{name} still answers after its stop command", name=spec.name)


def _drop_started(name: str) -> None:
    started = _read("started.json")
    if started.pop(name, None) is not None:
        _write("started.json", started)


def _lock() -> FileLock:
    _dir().mkdir(parents=True, exist_ok=True)
    return FileLock(str(_dir() / "slot.lock"), timeout=LOCK_WAIT_SECONDS)


def _in_progress() -> Outcome:
    return Outcome.failure(
        EXIT_BUSY, "use_in_progress",
        t("Another `nexgen local` command is changing the model right now; try again in a minute"),
    )


def stop(specs: list[ModelSpec]) -> Outcome:
    """Stop whatever answers and free the use."""
    try:
        with _lock():
            stopped: list[str] = []
            for spec in specs:
                if not probe(spec):
                    continue
                reason = stop_model(spec)
                if reason:
                    return Outcome.failure(EXIT_FAILED, "stop_failed", reason, stopped=stopped)
                stopped.append(spec.name)
            _forget("usage.json")
    except LockTimeout:
        return _in_progress()
    return Outcome(EXIT_OK, {"ok": True, "stopped": stopped})


def stop_plan(specs: list[ModelSpec]) -> Outcome:
    """`stop --dry-run`: the models that would be stopped. Starts, stops and writes nothing."""
    return Outcome(EXIT_OK, {"ok": True, "dry_run": True, "stopped": [], "would_stop": answering(specs)})


# --- starting -----------------------------------------------------------------------------------------


def _log_tail(name: str) -> list[str]:
    try:
        text = (_dir() / f"{name}.log").read_text(encoding="utf-8", errors="replace")
    except OSError:  # nexgen: allow reason="no log is reported as an empty tail"
        return []
    return [line[:300] for line in text.splitlines() if line.strip()][-LOG_TAIL_LINES:]


def _detach_kwargs(windows: bool) -> dict[str, Any]:
    """How a server is started apart from the terminal.

    On Windows it gets a console of its own that is never shown, which the programs it starts inherit. With
    no console at all (`DETACHED_PROCESS`) each console program under a `.cmd` launcher opened a visible one."""
    if not windows:
        return {"start_new_session": True}
    kwargs = no_window_kwargs()
    kwargs["creationflags"] = kwargs.get("creationflags", 0x08000000) | 0x00000200  # NO_WINDOW | NEW_PROCESS_GROUP
    return kwargs


def _spawn(spec: ModelSpec) -> subprocess.Popen:
    """Start the model detached from the terminal, its output in its own log, nothing read from stdin."""
    _dir().mkdir(parents=True, exist_ok=True)
    argv = windows_command_argv(list(spec.start))
    kwargs = _detach_kwargs(os.name == "nt")
    with open(_dir() / f"{spec.name}.log", "wb") as log:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **kwargs)


def _wait_ready(spec: ModelSpec, proc: subprocess.Popen) -> str | None:
    """None once the model answers; else why it did not."""
    deadline = time.monotonic() + spec.start_timeout
    while time.monotonic() < deadline:
        if probe(spec):
            return None
        code = proc.poll()
        if code is not None:
            return t("{name} exited with code {code} before it answered", name=spec.name, code=code)
        time.sleep(0.25)
    return t("{name} did not answer {health} within {seconds} seconds", name=spec.name, health=spec.health, seconds=spec.start_timeout)


def _abort_start(spec: ModelSpec, proc: subprocess.Popen) -> None:
    """Stop what this start launched, so a failed start leaves nothing loaded."""
    if spec.stop is not None:
        _run_stop_command(spec)
    kill_tree(proc.pid)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:  # nexgen: allow reason="the tree was killed; a launcher that lingers is reaped by the system"
        pass
    _drop_started(spec.name)


def start_model(spec: ModelSpec) -> Outcome | None:
    """Start the model and wait for it; None on success, else the failure outcome with the log's tail."""
    try:
        proc = _spawn(spec)
    except OSError as exc:
        return Outcome.failure(
            EXIT_FAILED, "start_failed",
            t("{name} could not be started ({program}): {error}", name=spec.name, program=spec.start[0], error=exc),
            log_tail=[],
        )
    started = _read("started.json")
    started[spec.name] = {"pid": proc.pid, "started_at": now().isoformat(timespec="seconds")}
    _write("started.json", started)
    reason = _wait_ready(spec, proc)
    if reason is None:
        return None
    _abort_start(spec, proc)
    return Outcome.failure(EXIT_FAILED, "start_failed", reason, pid=proc.pid, log_tail=_log_tail(spec.name))


# --- use ----------------------------------------------------------------------------------------------


def _busy(wanted: str, holder: dict) -> Outcome:
    return Outcome.failure(
        EXIT_BUSY, "busy",
        t("Cannot use {wanted}: in use by {holder} until {until}; try again later", wanted=wanted, holder=holder["model"], until=clock(holder["until"])),
        holder=holder["model"], until=holder["until"],
    )


def _mark_use(name: str, minutes: int) -> str:
    until = (now() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
    _write("usage.json", {"model": name, "until": until, "since": now().isoformat(timespec="seconds")})
    return until


def use(specs: list[ModelSpec], name: str, minutes: int, *, force: bool) -> Outcome:
    """Make `name` the model this machine runs, for `minutes` more minutes."""
    spec = next((s for s in specs if s.name == name), None)
    if spec is None:
        known = ", ".join(s.name for s in specs)
        return Outcome.failure(EXIT_INVALID, "unknown_model", t("Unknown model '{name}'; declared: {known}", name=name, known=known))
    try:
        with _lock():
            return _use_locked(specs, spec, minutes, force)
    except LockTimeout:
        return _in_progress()


def _use_locked(specs: list[ModelSpec], spec: ModelSpec, minutes: int, force: bool) -> Outcome:
    """The decision itself, with the machine lock held."""
    responding = answering(specs)
    holder = _active_use(set(responding))
    if holder and holder["model"] != spec.name and not force:
        return _busy(spec.name, holder)
    stopped: list[str] = []
    for other in specs:
        if other.name != spec.name and other.name in responding:
            reason = stop_model(other)
            if reason:
                return Outcome.failure(EXIT_FAILED, "stop_failed", reason, stopped=stopped)
            stopped.append(other.name)
    action = "renewed"
    if spec.name not in responding:
        failure = start_model(spec)
        if failure is not None:
            _forget("usage.json")
            failure.payload["stopped"] = stopped
            return failure
        action = "started"
    until = _mark_use(spec.name, minutes)
    return Outcome(EXIT_OK, {
        "ok": True, "action": action, "model": spec.name, "opencode_model": spec.opencode_model,
        "until": until, "stopped": stopped,
    })


def use_plan(specs: list[ModelSpec], name: str, minutes: int, *, force: bool) -> Outcome:
    """`use --dry-run`: what `use` would do, decided the same way and without doing it."""
    spec = next((s for s in specs if s.name == name), None)
    if spec is None:
        known = ", ".join(s.name for s in specs)
        return Outcome.failure(EXIT_INVALID, "unknown_model", t("Unknown model '{name}'; declared: {known}", name=name, known=known))
    responding = answering(specs)
    holder = _active_use(set(responding))
    if holder and holder["model"] != spec.name and not force:
        return _busy(spec.name, holder)
    return Outcome(EXIT_OK, {
        "ok": True, "dry_run": True, "model": spec.name, "minutes": minutes,
        "action": "would-renew" if spec.name in responding else "would-start",
        "would_stop": [other.name for other in specs if other.name != spec.name and other.name in responding],
    })
