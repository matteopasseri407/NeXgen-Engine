"""The merge of the target into the engine, under the host lock.

One job: take the lock, check the tree, write the journal, merge (again while a program holds a file open) and, when
git refuses, put the tree back and say why. Each function takes the `updater` module's view first and calls back
through it, so tests that replace `updater._git` still replace it; `updater.py` keeps the names.
"""
from __future__ import annotations

import argparse
import subprocess
import time
from pathlib import Path

from nexgen_core import update_channel, updater_lock
from nexgen_core.i18n import t
from nexgen_core.lock import LockTimeoutError, host_mutation
from nexgen_core.updater_errors import LockBusy, PostMergeError, UpdateError


def file_in_use(u, merge: subprocess.CompletedProcess[str]) -> bool:
    """True when a failed merge says a program holds a file open: only Windows refuses to replace one."""
    if not u.REFUSES_OPEN_FILES:
        return False
    text = " ".join((merge.stderr, merge.stdout)).lower()
    return any(mark in text for mark in ("unable to unlink", "permission denied", "being used by another process"))


def merge_waiting_for_files(u, engine_repo: Path, merge_mode: str, target: update_channel.TargetPlan, previous_head: str):
    """The merge, tried again a few times while a program holds one of the engine's files open.

    An agent CLI, an MCP server started from this tree or the antivirus lets go within seconds. Each failed try is
    put back first (`merge --abort`, then the tree it started clean from), so a retry never meets a half-new tree.
    """
    merge = u._git(engine_repo, "merge", merge_mode, target.ref, check=False)
    for wait in u.MERGE_RETRY_SECONDS:
        if merge.returncode == 0 or not u._file_in_use(merge):
            break
        u._git(engine_repo, "merge", "--abort", check=False)
        u._git(engine_repo, "reset", "--hard", previous_head, check=False)
        print(t("A program is holding a file of the engine open; trying again in {seconds}s...", seconds=f"{wait:g}"), flush=True)
        time.sleep(wait)
        merge = u._git(engine_repo, "merge", merge_mode, target.ref, check=False)
    return merge


def merge_step(
    u,
    *, args: argparse.Namespace, engine_repo: Path, data_repo: Path, state_dir: Path,
    target: update_channel.TargetPlan, split_topology: bool, merge_mode: str, mutation: Mutation,
    current: str, pin_file: Path | None,
) -> str | None:
    """Takes the host lock and merges the target. Returns what the merge printed.

    None means the unattended update gave the lock up to another sync and changed nothing.
    """
    lock = host_mutation("nexgen-update", state_dir=state_dir, timeout=u.UPDATE_LOCK_WAIT_SECONDS)
    try:
        lock.acquire()
    except LockTimeoutError:
        if args.unattended:
            print("Another sync is running on this machine; the unattended update is retried on the next beat.")
            return None
        raise LockBusy(
            f"another sync is running on this machine ({lock.lock_path}); retry in a minute"
        ) from None
    try:
        return _merge_locked(
            u, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir, target=target,
            split_topology=split_topology, merge_mode=merge_mode, mutation=mutation, current=current, pin_file=pin_file,
        )
    finally:
        lock.release()


def _merge_locked(
    u,
    *, engine_repo: Path, data_repo: Path, state_dir: Path, target: update_channel.TargetPlan,
    split_topology: bool, merge_mode: str, mutation: Mutation, current: str, pin_file: Path | None,
) -> str:
    # Whatever the guard did while we waited for the lock or for an
    # answer at the prompt, the merge needs the state checked above.
    # The lock covers ONLY the merge: pin (vault-push) and apply run
    # as child processes that take the same host lock themselves.
    # Holding it across them would deadlock (lock is not re-entrant
    # across processes, see lock.host_mutation). A guard cycle racing
    # between merge and apply is resolved by re-running apply.
    u._assert_mergeable(engine_repo, data_repo, target.ref, split_topology=split_topology)
    previous_head = u._git(engine_repo, "rev-parse", "HEAD").stdout.strip()
    mutation.previous_head, mutation.started = previous_head, True
    # Written before the engine moves and removed when the machine is whole again: a run that finds it
    # knows the one before was cut off between two steps.
    updater_lock.write_journal(
        state_dir, previous_head=previous_head, previous_label=u._came_from_label(current, previous_head, release=target.release),
        target_ref=target.ref, target_rev=target.rev, target_label=target.label, target_version=target.version,
        target_channel=target.channel, release=target.release, pin_file=str(pin_file) if pin_file else None, step="merge",
    )
    mutation.journaled = True
    merge = u._merge_waiting_for_files(engine_repo, merge_mode, target, previous_head)
    if merge.returncode != 0:
        _refuse_failed_merge(u, merge, engine_repo=engine_repo, target=target, merge_mode=merge_mode, previous_head=previous_head, mutation=mutation)
    return merge.stdout


def _refuse_failed_merge(
    u, merge: subprocess.CompletedProcess[str],
    *, engine_repo: Path, target: update_channel.TargetPlan, merge_mode: str, previous_head: str, mutation: Mutation,
) -> None:
    """Cleans up after a merge git refused and raises the error that says what happened. Never returns."""
    u._git(engine_repo, "merge", "--abort", check=False)
    ref_moved = u._git(engine_repo, "rev-parse", "HEAD").stdout.strip() != previous_head
    detail = (merge.stderr or merge.stdout or "merge failed").strip()
    if ref_moved:
        raise PostMergeError(
            f"merge {merge_mode} {target.label} failed after the engine ref moved: {detail}",
            previous_head=previous_head, engine_repo=engine_repo,
        )
    if u._file_in_use(merge):
        # The engine ref did not move, but a checkout that failed half way has replaced some files:
        # the tree was clean when the merge began, so putting it back is exact.
        u._git(engine_repo, "reset", "--hard", previous_head, check=False)
    u._assert_clean(engine_repo, label="engine after failed merge")
    if u._git(engine_repo, "rev-parse", "--quiet", "--verify", "MERGE_HEAD", check=False).returncode == 0:
        raise UpdateError("failed merge cleanup left an active merge")
    mutation.started = False
    hint = (
        t(" A program is holding a file of the engine open (an agent CLI, an MCP server, an antivirus): close it, then run the update again.")
        if u._file_in_use(merge) else ""
    )
    raise UpdateError(
        f"merge {merge_mode} {target.label}: {detail}\n"
        f"The merge was rolled back; {engine_repo} is still at {previous_head[:9]}.{hint}"
    )


class Mutation:
    """Where the engine was before the merge, and whether the merge has begun: what a rollback needs."""

    def __init__(self) -> None:
        self.previous_head = ""
        self.started = False
        self.journaled = False
