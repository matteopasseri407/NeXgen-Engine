"""The local models this machine runs: probe, start, stop and who is using them.

One job: make `status`, `use` and `stop` true. A 12 GB card holds one local model, and Orca does
not know it: two bots on two models would both load, and a bot whose server is down fails with a
connection error. So `use` runs under one exclusive lock per machine, stops whatever answers and does
not fit beside the model asked for (`video_memory`), starts it detached from the terminal, waits for
its health address and marks it "in use" for a few minutes. No queue, no waiting: whoever is refused
tries again later.

Commands are always lists of arguments, never a string handed to a shell, and nothing here reads
stdin. The records are `slot_state`'s; each model's log sits beside them. `status` only reads.
"""
from __future__ import annotations

import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

from filelock import FileLock
from filelock import Timeout as LockTimeout

from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs, windows_command_argv

from . import lock_check, preflight, slot_state, start_progress, strata_engine, unsloth_engine, video_memory
from .model_process import identity, kill_if_ours, kill_tree, pid_alive, probe
from .models_config import ModelSpec
from .slot_state import clock

DEFAULT_MINUTES = 15
#: A refused `use` must not wait: a second command that finds the lock taken gives up after this.
LOCK_WAIT_SECONDS = 2.0
STOP_COMMAND_SECONDS = 60
STOP_WAIT_SECONDS = 30
LOG_TAIL_LINES = 15
__all__ = ["Outcome", "answering", "clock", "pid_alive", "probe", "status", "stop", "stop_named", "stop_plan", "use",
           "use_plan"]
EXIT_OK, EXIT_FAILED, EXIT_INVALID, EXIT_BUSY = 0, 1, 2, 3


@dataclass
class Outcome:
    """What a command did: the exit code and the JSON-ready payload."""

    code: int
    payload: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def failure(cls, code: int, error: str, message: str, **extra: Any) -> Outcome:
        return cls(code, {"ok": False, "error": error, "message": message, **extra})


# --- status -------------------------------------------------------------------------------------------


def answering(specs: list[ModelSpec]) -> list[str]:
    """Names of the models that answer, probed together: a closed port costs seconds on Windows."""
    if not specs:
        return []
    with ThreadPoolExecutor(max_workers=len(specs)) as pool:
        answers = list(pool.map(probe, specs))
    return [spec.name for spec, answered in zip(specs, answers) if answered]


def problems(responding: list[str], specs: list[ModelSpec] | None = None) -> list[str]:
    """What is wrong when these answer together, or nothing when they fit the card's memory."""
    if len(responding) < 2:
        return []
    running = [spec for spec in specs or [] if spec.name in responding]
    if running and video_memory.fits(running):
        return []
    names = ", ".join(responding)
    if running and all(spec.vram_gb is not None for spec in running):
        return [t(
            "{names} answer at the same time and need {need} GB of video memory, more than the card gives: "
            "run `nexgen local use <name>` to keep what fits",
            names=names, need=sum(spec.vram_gb or 0 for spec in running))]
    return [t(
        "{names} answer at the same time, and the card holds one model: run `nexgen local use <name>` to keep one",
        names=names,
    )]


def status(specs: list[ModelSpec]) -> Outcome:
    """Read-only: which models answer, which are in use and until when, and what is wrong.

`safe` is false when models answer together that do not fit the card, or one answers outside the lock;
`running_together` and `outside_the_lock` name them, and `problems` carries the sentence with the remedy."""
    responding = answering(specs)
    held = slot_state.active_uses(set(responding))
    models = [
        {
            "name": spec.name, "responding": spec.name in responding, "in_use": spec.name in held,
            "opencode_model": spec.opencode_model, "note": spec.note, "vram_gb": spec.vram_gb,
            "last_start_seconds": slot_state.start_seconds(spec.name),
            "gate_port": spec.gate.port if spec.gate else None,
        }
        for spec in specs
    ]
    outside = lock_check.outside_the_lock(responding, set(held))
    crowded = problems(responding, specs)
    together = responding if crowded else []
    return Outcome(EXIT_OK, {
        "ok": True, "models": models, "in_use": slot_state.last_use(held),
        "safe": not outside and not together, "running_together": together, "outside_the_lock": outside,
        "problems": crowded + lock_check.messages(outside),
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
            stderr=subprocess.DEVNULL, check=False, **no_window_kwargs(),
            timeout=strata_engine.STOP_SECONDS if spec.engine == strata_engine.ENGINE else STOP_COMMAND_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):  # nexgen: allow reason="a stop that fails is judged by whether the model still answers"
        pass


def _end_started(spec: ModelSpec, record: dict, notes: list[str]) -> str:
    """End the process of the record; when the id is not provably it, end nothing, forget it and say so."""
    if kill_if_ours(int(record["pid"]), record):
        return ""
    slot_state.drop_started(spec.name)
    said = t("{name}: process {pid} is not the one nexgen started, or cannot be checked: nothing was closed and "
             "its record was removed", name=spec.name, pid=record["pid"])
    notes.append(said)
    return said


def _stop_unsloth(spec: ModelSpec, notes: list[str]) -> str | None:
    """Unload the model through Unsloth, then end the server only when nexgen started it."""
    try:
        unsloth_engine.unload(spec.port, spec.served_model, spec.api_key_env)
    except (OSError, ValueError):  # nexgen: allow reason="an unload that fails is judged by whether the model still answers"
        pass
    record = slot_state.started(spec.name)
    refused = _end_started(spec, record, notes) if record else ""
    if _wait_down(spec, STOP_WAIT_SECONDS):
        slot_state.drop_started(spec.name)
        return None
    still = t("{name} is still loaded after Unsloth was asked to unload it", name=spec.name)
    return f"{still}. {refused}" if refused else still


def stop_model(spec: ModelSpec, notes: list[str]) -> str | None:
    """Stop a model that answers; None when it is down, else why it could not be stopped.

    `notes` receives what the person must be told even when the stop succeeds."""
    if spec.engine == unsloth_engine.ENGINE:
        return _stop_unsloth(spec, notes)
    # Strata's start command returns at once: its process id is not the server's, and may be anyone's by now.
    record = {} if spec.engine == strata_engine.ENGINE else slot_state.started(spec.name)
    if spec.stop is None and not record:
        return t(
            "{name} answers but nexgen did not start it and it declares no `stop` command: stop it yourself",
            name=spec.name,
        )
    if spec.stop is not None:
        _run_stop_command(spec)
        if _wait_down(spec, STOP_WAIT_SECONDS):
            slot_state.drop_started(spec.name)
            return None
    refused = _end_started(spec, record, notes) if record else ""
    if refused and spec.stop is None:
        return refused  # nothing was done that could bring it down: no wait
    if _wait_down(spec, STOP_WAIT_SECONDS):
        slot_state.drop_started(spec.name)
        return None
    still = t("{name} still answers after its stop command", name=spec.name)
    return f"{still}. {refused}" if refused else still


def _lock() -> FileLock:
    slot_state.directory().mkdir(parents=True, exist_ok=True)
    return FileLock(str(slot_state.directory() / "slot.lock"), timeout=LOCK_WAIT_SECONDS)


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
            notes: list[str] = []
            for spec in specs:
                if not probe(spec):
                    continue
                reason = stop_model(spec, notes)
                if reason:
                    return Outcome.failure(EXIT_FAILED, "stop_failed", reason, stopped=stopped)
                stopped.append(spec.name)
            slot_state.forget("usage.json")
    except LockTimeout:
        return _in_progress()
    return Outcome(EXIT_OK, {"ok": True, "stopped": stopped, **({"notes": notes} if notes else {})})


def stop_plan(specs: list[ModelSpec]) -> Outcome:
    """`stop --dry-run`: the models that would be stopped. Starts, stops and writes nothing."""
    return Outcome(EXIT_OK, {"ok": True, "dry_run": True, "stopped": [], "would_stop": answering(specs)})


def stop_named(specs: list[ModelSpec], name: str) -> Outcome:
    """Stop one model, under the machine lock; the gate's idle watcher uses it, never all of them."""
    spec = next((s for s in specs if s.name == name), None)
    if spec is None:
        return _unknown(specs, name)
    try:
        with _lock():
            if not probe(spec):
                return Outcome(EXIT_OK, {"ok": True, "stopped": []})
            notes: list[str] = []
            reason = stop_model(spec, notes)
            if reason:
                return Outcome.failure(EXIT_FAILED, "stop_failed", reason)
            return Outcome(EXIT_OK, {"ok": True, "stopped": [name], **({"notes": notes} if notes else {})})
    except LockTimeout:
        return _in_progress()


# --- starting -----------------------------------------------------------------------------------------


def _log_tail(name: str) -> list[str]:
    try:
        text = (slot_state.directory() / f"{name}.log").read_text(encoding="utf-8", errors="replace")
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
    slot_state.directory().mkdir(parents=True, exist_ok=True)
    argv = windows_command_argv(list(spec.start))
    kwargs = _detach_kwargs(os.name == "nt")
    with open(slot_state.directory() / f"{spec.name}.log", "wb") as log:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **kwargs)


def _wait_ready(spec: ModelSpec, proc: subprocess.Popen) -> str | None:
    """None once the model answers; else why it did not."""
    deadline = time.monotonic() + spec.start_timeout
    while time.monotonic() < deadline:
        if probe(spec):
            return None
        code = proc.poll()
        if code is not None and not (code == 0 and spec.engine == strata_engine.ENGINE):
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
    slot_state.drop_started(spec.name)


def _confirm_started(spec: ModelSpec, pid: int) -> None:
    """Record the program the process is once it answers: a launcher script may have replaced itself with it."""
    found = identity(pid)
    if found and found["created"] == slot_state.started(spec.name).get("created"):
        slot_state.record_started(spec.name, pid, found)


def _start_unsloth(spec: ModelSpec) -> Outcome | None:
    """Unsloth's server (when none is up) and its load with the saved settings."""
    launched: list[subprocess.Popen] = []

    def server() -> subprocess.Popen:
        launched.append(_spawn(spec))
        slot_state.record_started(spec.name, launched[0].pid, identity(launched[0].pid))
        return launched[0]

    try:
        unsloth_engine.bring_up(spec.port, spec.served_model, spec.api_key_env, spec.start_timeout, server)
        if probe(spec):
            if launched:
                _confirm_started(spec, launched[0].pid)
            return None
        reason = t("Unsloth answered the load but {name} is not loaded", name=spec.name)
    except (OSError, ValueError, RuntimeError) as exc:
        reason = t("{name} could not be loaded by Unsloth: {error}", name=spec.name, error=exc)
    if launched:
        _abort_start(spec, launched[0])
    tail = _log_tail(spec.name) if launched else []
    error = "insufficient_memory" if preflight.out_of_memory([*tail, reason]) else "start_failed"
    return Outcome.failure(EXIT_FAILED, error, reason, log_tail=tail)


def start_model(spec: ModelSpec) -> Outcome | None:
    """Start the model and wait for it; None on success, else the failure outcome with the log's tail."""
    if spec.engine == unsloth_engine.ENGINE:
        return _start_unsloth(spec)
    try:
        proc = _spawn(spec)
    except OSError as exc:
        return Outcome.failure(
            EXIT_FAILED, "start_failed",
            t("{name} could not be started ({program}): {error}", name=spec.name, program=spec.start[0], error=exc),
            log_tail=[],
        )
    slot_state.record_started(spec.name, proc.pid, identity(proc.pid))
    reason = _wait_ready(spec, proc)
    if reason is None:
        _confirm_started(spec, proc.pid)
        return None
    _abort_start(spec, proc)
    tail = _log_tail(spec.name)
    error = "insufficient_memory" if spec.engine and preflight.out_of_memory(tail) else "start_failed"
    return Outcome.failure(EXIT_FAILED, error, reason, pid=proc.pid, log_tail=tail)


# --- use ----------------------------------------------------------------------------------------------


def _busy(wanted: str, holder: dict) -> Outcome:
    return Outcome.failure(
        EXIT_BUSY, "busy",
        t("Cannot use {wanted}: in use by {holder} until {until}; try again later", wanted=wanted, holder=holder["model"], until=clock(holder["until"])),
        holder=holder["model"], until=holder["until"],
    )


def _unknown(specs: list[ModelSpec], name: str) -> Outcome:
    known = ", ".join(s.name for s in specs)
    return Outcome.failure(EXIT_INVALID, "unknown_model", t("Unknown model '{name}'; declared: {known}", name=name, known=known))


def use(specs: list[ModelSpec], name: str, minutes: int, *, force: bool,
        say: Callable[[str], None] | None = None) -> Outcome:
    """Make `name` the model this machine runs, for `minutes` more minutes; `say` gets the progress of a start."""
    spec = next((s for s in specs if s.name == name), None)
    if spec is None:
        return _unknown(specs, name)
    try:
        with _lock():
            return _use_locked(specs, spec, minutes, force, say)
    except LockTimeout:
        return _in_progress()


def _blocker(specs: list[ModelSpec], spec: ModelSpec, force: bool) -> tuple[Outcome | None, list[str], list[ModelSpec]]:
    """The reason not to act, the models answering now and those that must stop for `spec`."""
    responding = answering(specs)
    running = [s for s in specs if s.name in responding and s.name != spec.name]
    kept = video_memory.alongside(spec, running)
    leaving = [other for other in running if other not in kept]
    problem = None if spec.name in responding else preflight.missing(spec)
    if problem:
        return Outcome.failure(EXIT_FAILED, *problem), responding, leaving
    held = slot_state.active_uses(set(responding))
    holder = next((other.name for other in leaving if other.name in held), None)
    if holder and not force:
        return _busy(spec.name, {"model": holder, "until": held[holder]}), responding, leaving
    return None, responding, leaving


def _timed_start(spec: ModelSpec, say: Callable[[str], None] | None) -> tuple[Outcome | None, int]:
    """Start the model with signs of life; the failure (or None) and the seconds it took."""
    began = time.monotonic()
    taken = preflight.port_taken(spec)
    if taken:
        return Outcome.failure(EXIT_FAILED, *taken), 0
    with start_progress.heartbeat(spec, say):
        failure = start_model(spec)
    seconds = int(round(time.monotonic() - began))
    if failure is None:
        slot_state.record_start_seconds(spec.name, seconds)
    return failure, seconds


def _use_locked(specs: list[ModelSpec], spec: ModelSpec, minutes: int, force: bool,
                say: Callable[[str], None] | None) -> Outcome:
    """The decision itself, with the machine lock held."""
    refusal, responding, leaving = _blocker(specs, spec, force)
    if refusal is not None:
        return refusal
    stopped: list[str] = []
    notes: list[str] = []
    for other in leaving:
        reason = stop_model(other, notes)
        if reason:
            return Outcome.failure(EXIT_FAILED, "stop_failed", reason, stopped=stopped)
        stopped.append(other.name)
    action, took = "renewed", {}
    if spec.name not in responding:
        failure, seconds = _timed_start(spec, say)
        took = {"seconds": seconds}
        if failure is not None:
            if not set(responding) - set(stopped):
                slot_state.forget("usage.json")
            failure.payload.update(stopped=stopped, **took)
            return failure
        action = "started"
    until = slot_state.mark_use(spec.name, minutes, set(responding) - set(stopped) | {spec.name})
    return Outcome(EXIT_OK, {
        "ok": True, "action": action, "model": spec.name, "opencode_model": spec.opencode_model,
        "until": until, "stopped": stopped, **took, **({"notes": notes} if notes else {}),
    })


def use_plan(specs: list[ModelSpec], name: str, minutes: int, *, force: bool) -> Outcome:
    """`use --dry-run`: what `use` would do, decided the same way and without doing it."""
    spec = next((s for s in specs if s.name == name), None)
    if spec is None:
        return _unknown(specs, name)
    refusal, responding, leaving = _blocker(specs, spec, force)
    if refusal is not None:
        return refusal
    return Outcome(EXIT_OK, {
        "ok": True, "dry_run": True, "model": spec.name, "minutes": minutes,
        "action": "would-renew" if spec.name in responding else "would-start",
        "would_stop": [other.name for other in leaving],
    })
