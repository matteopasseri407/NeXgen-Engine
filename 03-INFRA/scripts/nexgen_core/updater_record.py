"""What each update attempt did, kept on disk, and the words that say why one was undone.

One job: the record of `nexgen update`. One file per attempt in the state directory, the last five kept, with the
step that failed and its cause stored as facts, so the update and the doctor can each say them in the reader's
language. Credentials are removed by shape before anything is written.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from nexgen_core import secret_shapes
from nexgen_core.action_notes import ERROR
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.updater_errors import EXIT_ROLLBACK_FAILED

FOLDER = "update-log"
KEEP = 5
#: How much of a cause fits in the one line a person reads, and of a failure in the file.
CAUSE_LENGTH = 120
DETAIL_LENGTH = 4000
#: The outcomes that say where the engine ended up; an attempt stopped before the merge says nothing about it.
SETTLED = ("updated", "rolled_back", "rollback_failed")


def cause_of(said: str) -> str:
    """The line of a failure that names it: git's or the sync's own error, otherwise the last thing said."""
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    if not lines:
        return ""
    named = [line for line in lines if any(mark in line for mark in (ERROR.strip(), "fatal:", "error:", "\u2717"))]
    line = secret_shapes.redact_url(named[0] if named else lines[-1])
    return line if len(line) <= CAUSE_LENGTH else line[: CAUSE_LENGTH - 3].rstrip() + "..."


def reason(step: str, cause: str) -> str:
    label = {
        "merge": t("the new version could not be merged"),
        "pin": t("the engine pin was not published"),
        "apply": t("'nexgen sync' failed"),
        "deploy": t("a server stack did not rebuild"),
        "doctor-after": t("the check after the update found a new problem"),
    }.get(step) or t("a step of the update failed")
    return f"{label} ({cause.rstrip('.')})" if cause else label


def next_step(step: str) -> str:
    if step == "pin":
        return t("Check the connection to the Vault, then run 'nexgen update' again.")
    return t("Run 'nexgen doctor', then 'nexgen update' again.")


def _paths(state_dir: Path) -> list[Path]:
    """Oldest first: the names start with the moment the attempt was written."""
    return sorted((state_dir / FOLDER).glob("*.json"))


def write(state_dir: Path, record: dict[str, Any]) -> None:
    now = time.time_ns()
    stamped = {"at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now // 10**9)), **record}
    text = secret_shapes.redact_url(json.dumps(stamped, ensure_ascii=False, indent=2))
    try:
        (state_dir / FOLDER).mkdir(parents=True, exist_ok=True)
        atomic_write_text(state_dir / FOLDER / f"{now:020d}-{os.getpid()}.json", text + "\n")
        for old in _paths(state_dir)[:-KEEP]:
            old.unlink(missing_ok=True)
    except OSError as exc:  # nexgen: allow reason="a record that cannot be written must not change what the update did"
        print(t("The record of this update could not be written: {error}", error=exc))


def latest(state_dir: Path) -> dict[str, Any]:
    """The newest attempt that moved the engine, or {}."""
    for path in reversed(_paths(state_dir)):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # nexgen: allow reason="an unreadable record is one attempt less to report"
            continue
        if isinstance(record, dict) and record.get("outcome") in SETTLED:
            return record
    return {}


def remember(run, code: int) -> None:
    """Records the attempt an `UpdateRun` just ended; a look, or a run with nothing to do, leaves none."""
    report, failure = run.report, run.failure
    if run.args.check or run.state_dir is None:
        return
    if report.updated:
        outcome = "updated"
    elif code == EXIT_ROLLBACK_FAILED:
        outcome = "rollback_failed"
    elif report.rolled_back:
        outcome = "rolled_back"
    elif report.error:
        outcome = "stopped"
    else:
        return
    error = report.error or {}
    detail = "\n".join([str(failure or error.get("message", "")), *getattr(failure, "notes", [])])
    write(run.state_dir, {
        "outcome": outcome, "from": report.from_version, "to": report.to_version, "step": error.get("step", ""),
        "cause": getattr(failure, "cause", "") or cause_of(str(error.get("message", ""))),
        "detail": detail.strip()[:DETAIL_LENGTH], "steps": report.steps, "exit": code,
    })
