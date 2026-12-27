"""The merge of the target into the engine, under the host lock.

One job: take the lock, check the tree, write the journal, move the folder to the commit prepared aside and, when git
refuses, put back what had moved and say why. Each function takes the `updater` module's view first and calls back
through it, so tests that replace `updater._git` still replace it; `updater.py` keeps the names.
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from nexgen_core import update_channel, updater_lock, updater_tree
from nexgen_core.i18n import t
from nexgen_core.lock import LockTimeoutError, host_mutation
from nexgen_core.updater_errors import LockBusy, PostMergeError, UpdateError


def file_in_use(u, merge: subprocess.CompletedProcess[str]) -> bool:
    """True when a failed merge says a program holds a file open: only Windows refuses to replace one."""
    if not u.REFUSES_OPEN_FILES:
        return False
    text = " ".join((merge.stderr, merge.stdout)).lower()
    return any(mark in text for mark in ("unable to unlink", "permission denied", "being used by another process"))


def merge_step(
    u,
    *, args: argparse.Namespace, engine_repo: Path, state_dir: Path,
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
            print(t("Another sync is running on this machine; the unattended update is retried on the next "
                    "beat."))
            return None
        raise LockBusy(
            f"another sync is running on this machine ({lock.lock_path}); retry in a minute"
        ) from None
    try:
        return _merge_locked(
            u, engine_repo=engine_repo, state_dir=state_dir, target=target,
            split_topology=split_topology, merge_mode=merge_mode, mutation=mutation, current=current, pin_file=pin_file,
        )
    finally:
        lock.release()


def _merge_locked(
    u,
    *, engine_repo: Path, state_dir: Path, target: update_channel.TargetPlan,
    split_topology: bool, merge_mode: str, mutation: Mutation, current: str, pin_file: Path | None,
) -> str:
    # Whatever the guard did while we waited for the lock or for an
    # answer at the prompt, the merge needs the state checked above.
    # The lock covers ONLY the merge: pin (vault-push) and apply run
    # as child processes that take the same host lock themselves.
    # Holding it across them would deadlock (lock is not re-entrant
    # across processes, see lock.host_mutation). A guard cycle racing
    # between merge and apply is resolved by re-running apply.
    to = u._assert_mergeable(engine_repo, state_dir, target.ref, split_topology=split_topology)
    previous_head = u._git(engine_repo, "rev-parse", "HEAD").stdout.strip()
    mutation.previous_head, mutation.started = previous_head, True
    # Written before the engine moves and removed when the machine is whole again: a run that finds it
    # knows the one before was cut off between two steps.
    updater_lock.write_journal(
        state_dir, previous_head=previous_head, previous_label=u._came_from_label(current, previous_head, release=target.release),
        target_ref=target.ref, target_rev=target.rev, target_label=target.label, target_version=target.version,
        target_channel=target.channel, release=target.release, pin_file=str(pin_file) if pin_file else None, step="merge",
        fails_before=mutation.fails_before,
    )
    mutation.journaled = True
    # The commit is ready, so this only moves the folder to it: git checks every file first, keeps what is changed
    # or staged, and refuses to write over a file of the person's, an ignored one included.
    command = ["merge", merge_mode, "--ff-only", "--no-overwrite-ignore", to]
    if u._git(engine_repo, "config", "--bool", "merge.autostash", check=False).stdout.strip() == "true":
        command.insert(1, "--no-autostash")  # a kill would leave the person's changes in git's drawer
    merge = updater_tree.move(u, engine_repo, state_dir, command, to)
    if merge.returncode != 0:
        _refuse_failed_merge(u, merge, engine_repo=engine_repo, state_dir=state_dir, target=target, previous_head=previous_head, mutation=mutation)
    return merge.stdout


def _refuse_failed_merge(
    u, merge: subprocess.CompletedProcess[str],
    *, engine_repo: Path, state_dir: Path, target: update_channel.TargetPlan, previous_head: str, mutation: Mutation,
) -> None:
    """Cleans up after a move git refused and raises the error that says what happened. Never returns."""
    detail = (merge.stderr or merge.stdout or "merge failed").strip()
    if u._git(engine_repo, "rev-parse", "HEAD").stdout.strip() != previous_head:
        raise PostMergeError(
            f"the move to {target.label} failed after the engine ref moved: {detail}",
            previous_head=previous_head, engine_repo=engine_repo,
        )
    updater_tree.settle(u, engine_repo, state_dir)
    mutation.started = False
    hint = (
        t(" A program is holding a file of the engine open (an agent CLI, an MCP server, an antivirus): close it, then run the update again.")
        if u._file_in_use(merge) else ""
    )
    raise UpdateError(f"{target.label} could not be installed: {detail}\nNothing changed: {engine_repo} is still at {previous_head[:9]}.{hint}")


class Mutation:
    """Where the engine was before the merge, and whether the merge has begun: what a rollback needs."""

    def __init__(self) -> None:
        self.previous_head = ""
        #: What the doctor counted before the update: a run that finishes a cut-off one compares with it.
        self.fails_before: int | None = None
        self.started = False
        self.journaled = False
