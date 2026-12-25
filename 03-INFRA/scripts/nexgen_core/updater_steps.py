#!/usr/bin/env python3
"""Names every step of an update, says which one it is on, bounds its time and keeps the record.

One job: so that nobody watching an update (a person, or a bot that relays it to a phone) ever has to guess
whether it is working or stuck. Each step prints one short numbered line before it starts, runs under its own
time limit, and leaves a row (name, outcome, seconds) that the `--json` answer and the closing summary read.
The limits live here and nowhere else; `NEXGEN_UPDATE_TIMEOUT_SCALE` multiplies all of them at once.
"""
from __future__ import annotations

import contextlib
import contextvars
import os
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from nexgen_core.i18n import t

#: The one variable that lengthens (or, for a test, shortens) every limit below.
SCALE_ENV = "NEXGEN_UPDATE_TIMEOUT_SCALE"
#: Seconds one command of a step may take before the update stops and goes back. The merge and the
#: doctor are local work; the pin is a git push; apply and deploy install things over the network.
LIMITS: dict[str, float] = {
    "fetch": 120.0,
    "doctor-before": 120.0,
    "merge": 120.0,
    "pin": 300.0,
    "apply": 600.0,
    "deploy": 600.0,
    "doctor-after": 120.0,
}
DEFAULT_LIMIT = 120.0

_active_limit: contextvars.ContextVar[float | None] = contextvars.ContextVar("update_step_limit", default=None)
#: True while `--json` is answering: everything a person reads goes to stderr, stdout is the one object.
json_mode: contextvars.ContextVar[bool] = contextvars.ContextVar("update_json_mode", default=False)


def child_stdout() -> int | None:
    """Where a program the updater starts writes: stderr in `--json` mode (descriptor 2), the terminal otherwise."""
    return 2 if json_mode.get() else None


def timeout_scale(environ: Mapping[str, str] | None = None) -> float:
    """The multiplier the person asked for; anything that is not a positive number is 1."""
    raw = (os.environ if environ is None else environ).get(SCALE_ENV, "").strip()
    try:
        value = float(raw) if raw else 1.0
    except ValueError:
        return 1.0
    return value if value > 0 and value == value and value != float("inf") else 1.0


def limit_for(step: str, environ: Mapping[str, str] | None = None) -> float:
    """The time one command of `step` may take."""
    return LIMITS.get(step, DEFAULT_LIMIT) * timeout_scale(environ)


def active_limit() -> float | None:
    """The limit of the step that is running now, or None outside every step."""
    return _active_limit.get()


@dataclass
class Report:
    """What an update did, in the shape the `--json` answer and the summary read."""

    from_version: str = ""
    to_version: str = ""
    updated: bool = False
    rolled_back: bool = False
    seconds: float = 0.0
    steps: list[dict[str, Any]] = field(default_factory=list)
    doctor: dict[str, dict[str, int | None] | None] = field(default_factory=lambda: {"before": None, "after": None})
    error: dict[str, str] | None = None
    #: The first lines of the release notes, for the person's closing summary.
    notes: list[str] = field(default_factory=list)
    #: True when a release newer than the installed one was found.
    available: bool = False
    #: The engine commit the update started from.
    previous_commit: str | None = None
    started: float = field(default_factory=time.monotonic)

    def as_json(self) -> dict[str, Any]:
        """The one object `--json` prints."""
        return {
            "from": self.from_version, "to": self.to_version, "updated": self.updated, "available": self.available,
            "steps": self.steps, "rolled_back": self.rolled_back, "doctor": self.doctor, "error": self.error,
            "notes": self.notes, "previous_commit": self.previous_commit, 
            # Kept for who reads it, always empty: no command of git's goes back without dropping what was saved since.
            "rollback_command": None,
            "seconds": round(time.monotonic() - self.started, 1),
        }


def headlines(changelog: str, limit: int = 2) -> list[str]:
    """The first bullets of the release notes: what changed, in the words the maintainer wrote."""
    bullets = [line.strip() for line in changelog.splitlines() if line.strip().startswith("- ")]
    return [bullet if len(bullet) <= 110 else bullet[:107].rstrip() + "..." for bullet in bullets[:limit]]


def record_failure(report: Report, exc: BaseException, fallback_step: str) -> None:
    """Notes why the update failed when no step did already (a refusal before the first step, a check after the last)."""
    if report.error is None:
        step = getattr(exc, "step", None) or (report.steps[-1]["name"] if report.steps else fallback_step)
        report.error = {"step": step, "message": str(exc)[:500], "remedy": remedy_for(step, exc)}


def remedy_for(step: str, exc: BaseException) -> str:
    """What to do about a failed step, in one sentence a person can act on."""
    if getattr(exc, "remedy", None):
        return str(exc.remedy)
    if getattr(exc, "waited", None) is not None:
        return t(
            "A step ran out of time. If this machine is only slow, run it again with {env}=3 "
            "(every limit three times longer); otherwise find what '{step}' was waiting for.",
            env=SCALE_ENV, step=step,
        )
    return t("Run 'nexgen doctor' to see what is wrong, then run 'nexgen update --yes' again.")


class StepLog:
    """The numbered steps of one update run."""

    def __init__(
        self, report: Report, *, total: int, environ: Mapping[str, str] | None = None,
        on_start: Callable[[str], None] | None = None,
    ) -> None:
        self.report = report
        self.total = total
        self.environ = environ
        self.on_start = on_start
        self._done = 0

    @contextlib.contextmanager
    def step(self, name: str, message: str) -> Iterator[float]:
        """One step: print its line, run it under its limit, record the outcome, re-raise a failure."""
        self._done += 1
        print(f"{self._done}/{self.total} {message}...", flush=True)
        if self.on_start is not None:
            self.on_start(name)
        limit = limit_for(name, self.environ)
        row: dict[str, Any] = {"name": name, "outcome": "running", "seconds": 0.0}
        self.report.steps.append(row)
        started = time.monotonic()
        token = _active_limit.set(limit)
        try:
            yield limit
        except BaseException as exc:
            row["outcome"] = "timeout" if getattr(exc, "waited", None) is not None else (
                "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed")
            if self.report.error is None:
                self.report.error = {"step": name, "message": str(exc)[:500], "remedy": remedy_for(name, exc)}
            raise
        else:
            row["outcome"] = "ok"
        finally:
            _active_limit.reset(token)
            row["seconds"] = round(time.monotonic() - started, 1)
