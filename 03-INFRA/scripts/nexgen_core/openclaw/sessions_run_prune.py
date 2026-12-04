"""Delete the stored sessions that were one run, never a chat a person returns to.

One job: pick the run sessions the hourly groom may remove - the session a
heartbeat job runs in when it is not answering right now, and the one a parity
measure leaves behind - and delete them with the OpenClaw CLI, so the chat list
holds conversations only.

Why this exists: an isolated job runs in a session of its own, keyed
`agent:<agent>:cron:<jobId>`, and nothing on the desktop Control UI hides that row
once the run is over. `openclaw sessions delete <key> --yes` removes the row and
leaves the job alone, and the next run rebuilds the session; `sessions archive`
is the verb that switches every job bound to the session off, so it is never used
here. A chat that merely hangs off a run session (`<agent>:dashboard:` and its
siblings) is a real conversation and is never selected: only the run key itself.

What is deleted is decided from the listing the groom already read, so the
read-only preview of the groom lists the keys and deletes nothing. A delete the
CLI refuses is said and skipped, never raised: a tidy-up that cannot run is not a
reason to switch the hourly job off.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.openclaw import automations, sessions_rows

#: The lane a `nexgen openclaw parity` measure leaves behind: a run, never a chat.
PARITY_LANE = "parity-"
#: Seconds a delete may take: the gateway answers this in one round trip.
DELETE_TIMEOUT_SECONDS = 60

#: `(argv, timeout) -> CompletedProcess`: the runner the groom executes commands with.
Run = Callable[[list[str], int], "subprocess.CompletedProcess[str]"]


def read_jobs(binary: str, run: Run) -> list[dict[str, Any]]:
    """Every job the scheduler lists, or none when it will not answer.

    A scheduler that refuses, hangs or prints something else is one answer: no job
    list. There is then no heartbeat run to recognise by id, and the parity
    measures are still found, so an unreachable scheduler narrows the tidy-up
    instead of stopping it.
    """
    try:
        proc = run([binary, "automations", "list", "--all", "--json"], automations.CLI_TIMEOUT_SECONDS)
    except (subprocess.TimeoutExpired, OSError):  # nexgen: allow reason="no scheduler answer, and parity needs none"
        return []
    if proc.returncode != 0:
        return []
    return automations.jobs_from_stdout(proc.stdout) or []


def heartbeat_job_ids(jobs: Iterable[Mapping[str, Any]]) -> frozenset[str]:
    """The ids of the jobs that are the proactive check, which run in a session of their own."""
    return frozenset(
        automations.job_id(job) for job in jobs
        if automations.is_heartbeat_job(job) and automations.job_id(job)
    )


def run_lane(key: str) -> str | None:
    """Which run lane this key sits on: `parity`, `cron`, or None when it is not one run.

    The lane is matched exactly, never by containment: a `:dashboard:` chat born
    inside a run session carries its parent's key in a field, not in its own, so a
    key is only a run when its own lane says so. A `cron` row belongs to whichever
    job owns the id, which the caller still has to check against the heartbeat jobs.
    """
    parts = key.split(":")
    if len(parts) < 3 or parts[0] != "agent" or not parts[1]:
        return None
    if parts[2].startswith(PARITY_LANE):
        return "parity"
    return "cron" if parts[2] == "cron" and len(parts) >= 4 else None


def is_quiet(entry: Mapping[str, Any]) -> bool:
    """Whether this row is quiet: a run the gateway says is still going is left to finish."""
    return (entry.get("status") or "") not in sessions_rows.BUSY_STATES


def is_run_session(key: str, heartbeat_ids: Iterable[str]) -> bool:
    """Whether this key is one run: a heartbeat job's run, or a parity measure."""
    lane = run_lane(key)
    if lane is None:
        return False
    return lane == "parity" or key.split(":")[3] in frozenset(heartbeat_ids)


def run_keys_to_prune(
    entries: Iterable[Mapping[str, Any]], heartbeat_ids: Iterable[str],
) -> list[str]:
    """The quiet run sessions this pass may delete, in listing order.

    A session the gateway says is running, active or starting is left to finish:
    deleting a row under a run that is still writing would lose that run's result.
    """
    ids = frozenset(heartbeat_ids)
    return [
        str(entry["key"]) for entry in entries
        if entry.get("key") and is_quiet(entry) and is_run_session(str(entry["key"]), ids)
    ]


def delete_run_session(binary: str, key: str, run: Run) -> tuple[bool, str]:
    """Delete one run session, and say why when the CLI refused.

    `--yes` skips the confirmation the hourly job cannot answer; `--json` asks for
    an answer a machine reads. Escaping the confirmation with a pipe is not done:
    the CLI is the only supported writer, and its own flag is the supported way.
    """
    try:
        proc = run([binary, "sessions", "delete", key, "--yes", "--json"], DELETE_TIMEOUT_SECONDS)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return False, t("failed: {error}", error=str(exc))
    if proc.returncode == 0:
        return True, ""
    said = (proc.stderr or proc.stdout or "").strip().splitlines()
    return False, t("failed: {error}", error=said[-1] if said else f"exit {proc.returncode}")


def prune_runs(
    entries: Iterable[Mapping[str, Any]],
    binary: str,
    *,
    run: Run | None = None,
    dry_run: bool = False,
    emit: Callable[[str], None] = print,
) -> list[str]:
    """Delete the run sessions of this listing, and return the keys it removed.

    A preview names them and deletes nothing, which is what the groom's read-only
    mode promises. A refusal is printed and skipped, so the next hour asks again
    and one run the gateway will not drop never costs the others their turn.
    """
    if run is None:  # resolved here so this module never imports its only caller at load time
        from nexgen_core.openclaw.sessions_groom import _run as groom_runner

        run = groom_runner
    quiet = [entry for entry in entries if is_quiet(entry)]
    # The scheduler is asked only when the listing holds a cron run: a listing of
    # chats alone must not cost the gateway a command nobody's answer is used by.
    asks_jobs = any(run_lane(str(entry.get("key") or "")) == "cron" for entry in quiet)
    heartbeat = heartbeat_job_ids(read_jobs(binary, run)) if asks_jobs else frozenset()
    removed: list[str] = []
    for key in run_keys_to_prune(quiet, heartbeat):
        if dry_run:
            emit(t("{key}: a run session, would be deleted", key=key))
            continue
        deleted, why = delete_run_session(binary, key, run)
        emit(t("{key}: {state}", key=key, state=t("deleted") if deleted else why))
        if deleted:
            removed.append(key)
    return removed
