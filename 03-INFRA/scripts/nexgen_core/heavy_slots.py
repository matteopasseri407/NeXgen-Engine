"""Heavy jobs start only while the computer can take them: by free memory and by whether a person is there.

One job: let a heavy run start, or keep it queued, and record what it used. The test suite's
`conftest.py` asks, so a `pytest` typed by hand counts as much as the one the contributor
check starts. The gate asks itself, before it starts a proof run, so the wait is not counted
against that run's time limit. Nothing that started is ever stopped. When the queue cannot
be written, or memory never frees up, the run goes on without; only a caller that asks for
`required` hears about the latter. While somebody plays, the queue simply holds.

A job starts if, after it, the reserve stays free: 25% of memory with a person at the
computer, 6% (and committed memory under 90%) when nobody is there. Its weight is what the
same command used the last time. `NEXGEN_TEST_SLOTS=0` switches the queue off, a number
above 0 also caps how many run at once; CI has it off. A killed run or waiter leaves the
queue by itself, because the system drops its lock.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, MutableMapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nexgen_core import computer
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_state_dir
from nexgen_core.processes import lower_priority

SLOTS_VAR = "NEXGEN_TEST_SLOTS"
#: Set on the process that holds a seat and inherited by its children: a pytest started
#: by a test must not wait for a second seat while its parent keeps the first.
HELD_VAR = "NEXGEN_TEST_SLOT_HELD"
#: Percent of installed memory that stays free, and the committed ceiling with nobody there.
SETTINGS = {"NEXGEN_RESERVE_PRESENT_PERCENT": 25, "NEXGEN_RESERVE_AWAY_PERCENT": 6, "NEXGEN_COMMIT_CEILING_PERCENT": 90}
#: A job this young has not yet taken its memory, so its estimate is still set aside.
SETTLE_SECONDS = 90.0
#: A hung run must not stop every other one for good.
MAX_WAIT_SECONDS = 3600.0
#: A waiter repeats why it waits this often, so a long wait is never silent.
REPEAT_SECONDS = 300.0
FOLDER = "nexgen-test-slots"
_GB = 1024 ** 3

if TYPE_CHECKING:  # imported where it is used: the gate also runs where filelock is not installed
    from filelock import FileLock


class SlotsBusy(Exception):
    """No seat freed up in time: the computer was busy, which says nothing about the code."""


def slot_dir() -> Path:
    """Where this computer's queue is. Resolve it before anything redirects the home."""
    return resolve_state_dir() / FOLDER


def slot_count(env: Mapping[str, str]) -> int | None:
    """0: no queue. A number: that many at once at most. None: as many as memory allows."""
    value = env.get(SLOTS_VAR, "").strip()
    if not value:
        return 0 if env.get("CI") else None
    try:
        return max(0, int(value))
    except ValueError:  # nexgen: allow reason="a mistyped number means the default, never a run that does not start"
        return None


def _percent(env: Mapping[str, str], name: str) -> int:
    value = env.get(name, "").strip()
    return int(value) if value.isdigit() else SETTINGS[name]


def _read(path: Path) -> dict[str, Any]:
    """A small JSON file as a dict; empty when it is missing or half written."""
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):  # nexgen: allow reason="no record or no memory of a weight yet: the careful default applies"
        return {}


class Seat:
    """One asker in the queue: a record beside a lock that the system drops if the process dies."""

    def __init__(self, directory: Path, job: str) -> None:
        from filelock import FileLock

        directory.mkdir(parents=True, exist_ok=True)
        stem = directory / f"job-{os.getpid()}-{time.monotonic_ns()}"
        self.record, self.lock = stem.with_suffix(".json"), FileLock(str(stem.with_suffix(".lock")))
        self.weights, self.key = directory / "weights.json", hashlib.sha1(job.encode()).hexdigest()[:16]
        self.lock.acquire(timeout=0)
        last = _read(self.weights).get(self.key)
        need = int(last) if last else computer.memory()[0] // 16
        self.data = {"name": job.split("\n")[-1][:60], "need": need, "since": time.time(), "running": False}
        self.write()

    def write(self, **changes: Any) -> None:
        self.data.update(changes)
        self.record.write_text(json.dumps(self.data), encoding="utf-8")

    def release(self) -> None:
        """Leave the queue; a job that ran leaves behind how much it weighed."""
        peak = computer.peak_bytes() if self.data["running"] else 0
        if peak:
            weights = _read(self.weights)
            weights.pop(self.key, None)
            weights[self.key] = peak
            self.weights.write_text(json.dumps(dict(list(weights.items())[-200:])), encoding="utf-8")
        self.record.unlink(missing_ok=True)
        self.lock.release()
        Path(self.lock.lock_file).unlink(missing_ok=True)


def jobs(directory: Path) -> list[dict[str, Any]]:
    """Who is in the queue and alive; what a dead process left behind is removed."""
    from filelock import FileLock, Timeout

    alive = []
    for record in directory.glob("job-*.json"):
        lock = FileLock(str(record.with_suffix(".lock")))
        try:
            lock.acquire(timeout=0)
        except Timeout:  # nexgen: allow reason="a held lock is the sign of a live owner"
            data = _read(record)
            if data:
                alive.append(data)
            continue
        record.unlink(missing_ok=True)
        lock.release()
        Path(lock.lock_file).unlink(missing_ok=True)
    return alive


def why_wait(running: list[dict[str, Any]], need: int, cap: int | None, env: Mapping[str, str]) -> str:
    """The rule of the queue: empty when a job of this weight may start now, else the reason."""
    person = computer.person_state(env)
    if person == computer.PLAYING:
        return "somebody is playing or watching something full screen: no new heavy job until it ends"
    if cap is not None and len(running) >= cap:
        return f"{len(running)} heavy run(s) already on this computer ({SLOTS_VAR}={cap})"
    total, free, used, limit = computer.memory()
    soon = sum(job["need"] for job in running if time.time() - job["since"] < SETTLE_SECONDS)
    away = person == computer.AWAY
    reserve = total * _percent(env, f"NEXGEN_RESERVE_{'AWAY' if away else 'PRESENT'}_PERCENT") // 100
    if free - soon - need < reserve:
        return (f"{max(0, free - soon) / _GB:.1f} GB free, this job needs about {need / _GB:.1f} GB and "
                f"{reserve / _GB:.1f} GB stay free")
    if away and used + soon + need > limit * _percent(env, "NEXGEN_COMMIT_CEILING_PERCENT") // 100:
        return "committed memory is near its limit"
    return ""


def take_slot(directory: Path, say: Callable[[str], None], env: MutableMapping[str, str] | None = None,
              *, poll: float = 1.0, max_wait: float = MAX_WAIT_SECONDS, required: bool = False,
              job: str = "") -> Seat | None:
    """Wait until the job may start and return its seat to release later; None means run without one.

    `env` is the environment of the run that gets the seat: it is marked there, so a pytest
    started with it takes no second one. `job` names the work whose weight is remembered; by
    default it is this folder and command line. With `required`, a wait that runs out raises
    `SlotsBusy` instead of letting the run go on.
    """
    env = os.environ if env is None else env
    cap = slot_count(env)
    if cap == 0 or env.get(HELD_VAR):
        return None
    seat = None
    try:
        from filelock import FileLock

        seat = Seat(directory, job or f"{os.getcwd()}\n{' '.join([Path(sys.argv[0]).name, *sys.argv[1:]])}")
        deadline, said = time.monotonic() + max_wait, float("-inf")
        while True:
            with FileLock(str(directory / "admit.lock"), timeout=60):  # two askers never count the same memory twice
                reason = why_wait([j for j in jobs(directory) if j["running"]], seat.data["need"], cap, env)
                if not reason:
                    seat.write(running=True, since=time.time())
            if not reason:
                env[HELD_VAR] = "1"
                computer.start_measuring()
                lower_priority()  # inherited by everything the job starts, detached processes too
                return seat
            if max_wait and computer.person_state(env) == computer.PLAYING:
                deadline = time.monotonic() + max_wait  # a game never runs out into "start anyway"
            if time.monotonic() >= deadline:
                break
            if time.monotonic() - said >= REPEAT_SECONDS:
                say(f"waiting for a test slot: {reason}. It starts by itself ({SLOTS_VAR}=0 skips the wait)")
                said = time.monotonic()
            time.sleep(poll)
    except (OSError, ImportError) as exc:
        say(f"test slots unavailable ({exc}): running without one")
        return None
    seat.release()
    if required:
        raise SlotsBusy(f"no test slot freed up in {max_wait:.0f}s")
    say(f"no test slot freed up in {max_wait:.0f}s: running without one")
    return None


def release_slot(seat: Seat | FileLock | None, env: MutableMapping[str, str] | None = None) -> None:
    """Give the seat back."""
    if seat is None:
        return
    seat.release()
    (os.environ if env is None else env).pop(HELD_VAR, None)


def summary(directory: Path) -> str:
    """One line for a person: who is at the computer, the reserve, who works and who waits."""
    env = os.environ
    person = computer.person_state(env)
    percent = _percent(env, f"NEXGEN_RESERVE_{'AWAY' if person == computer.AWAY else 'PRESENT'}_PERCENT")
    reserve = (t("no new heavy job") if person == computer.PLAYING
               else t("{percent}% of memory kept free", percent=percent))
    who = {computer.PLAYING: t("somebody is playing"), computer.PRESENT: t("somebody is at the computer"),
           computer.AWAY: t("nobody is at the computer")}[person]
    queue = jobs(directory) if directory.is_dir() else []
    working, waiting = ([j["name"] for j in queue if j["running"] is state] for state in (True, False))
    return t("{who}, {reserve}; working: {working}; waiting: {waiting}", who=who, reserve=reserve,
             working=", ".join(working) or "0", waiting=", ".join(waiting) or "0")
