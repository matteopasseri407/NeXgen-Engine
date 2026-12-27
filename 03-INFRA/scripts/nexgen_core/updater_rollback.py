"""Going back when an update fails after the engine moved, and putting right an update that was cut off.

One job: the way back. It returns the engine to where it was with the person's work on top, restores the pin, runs `nexgen sync` from the old tree
and says what happened. Each function takes the `updater` module's view first and calls back through it, so a test
that replaces `updater._run` or `_git` still replaces it; `updater.py` keeps the names as one-line wrappers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from nexgen_core import update_channel, updater_deadlocks, updater_exec, updater_lock, updater_pin, updater_record, updater_side, updater_tree
from nexgen_core.i18n import t
from nexgen_core.lock import LockTimeoutError, host_mutation
from nexgen_core.updater_errors import EXIT_ROLLBACK_FAILED, EXIT_ROLLED_BACK, PostMergeError, UpdateError
from nexgen_core.updater_steps import Report


def roll_back(
    u,
    exc: PostMergeError,
    *,
    entry: list[str],
    data_repo: Path,
    pin_file: Path | None,
    state_dir: Path,
    target: update_channel.TargetPlan,
    previous_label: str,
    unattended: bool,
    cut_off: bool = False,
) -> int:
    """Undoes an update that failed after the engine moved, and re-applies the old tree.

    `cut_off` is a rollback of an update that a previous run never finished: this run goes on to update again.

    Unattended updates always do this: with nobody there, leaving the engine
    half-upgraded meant the next beat read "already at the requested version"
    and the machine ran on a tree that had failed its own checks, with no
    alert. Interactive updates do it too, because a half-new machine is no
    better for having a person standing next to it. The difference is the
    memory: only an unattended rollback marks the release as rejected, since
    a person who asked for it can decide to try again.
    """
    # One line here; the whole of it is in the record of the attempt.
    print(f"nexgen update: ERROR: {(str(exc).splitlines() or [''])[0]}", file=sys.stderr)
    failed = (t("The unattended update to {label} failed; going back to {previous_label}.",
                label=target.label, previous_label=previous_label) if unattended else
              t("The update to {label} failed; going back to {previous_label}.",
                label=target.label, previous_label=previous_label))
    print(failed, file=sys.stderr)
    updater_lock.mark_step(state_dir, "rollback")
    if not _put_engine_back(u, exc, state_dir, target):
        return EXIT_ROLLBACK_FAILED
    notes = _realign(u, exc, entry=entry, data_repo=data_repo, pin_file=pin_file, previous_label=previous_label)
    if unattended:
        u._record_rejected(state_dir, target.ref, str(exc))
    exc.notes = tuple(notes)
    for note in notes:
        print(f"nexgen update: WARNING: {(note.splitlines() or [''])[0]}", file=sys.stderr)
    _say_rolled_back(exc, target, previous_label, unattended=unattended, cut_off=cut_off)
    return EXIT_ROLLED_BACK


def _put_engine_back(u, exc: PostMergeError, state_dir: Path, target: update_channel.TargetPlan) -> bool:
    """Returns the engine to where it was, under the host lock. False (and what to do) when it cannot."""
    try:
        with host_mutation("nexgen-update-rollback", state_dir=state_dir, timeout=u.UPDATE_LOCK_WAIT_SECONDS):
            go_back(u, exc.engine_repo, state_dir, exc.previous_head, target)
    except (LockTimeoutError, UpdateError, OSError) as rollback_exc:
        exc.notes = (str(rollback_exc),)
        print(t(
            "The update to {target} failed and going back failed too ({reason}). Nothing of yours was lost. "
            "Run 'nexgen update --yes' to repair it: it goes on from where this one stopped.",
            target=target.label,
            reason=(str(rollback_exc).splitlines() or [""])[0] if isinstance(rollback_exc, UpdateError) else type(rollback_exc).__name__,
        ), file=sys.stderr)
        return False
    return True


def arrived(u, engine_repo: Path, target_rev: str) -> bool:
    """Whether the engine's branch already carries the version an update was moving to."""
    return bool(target_rev) and updater_tree.is_ancestor(u._git, engine_repo, target_rev, "HEAD")


def go_back(u, engine_repo: Path, state_dir: Path, previous: str, target: update_channel.TargetPlan) -> None:
    """Moves the engine to `previous` with everything the person did since on top of it, saved or not.

    What was saved is laid on the old version away from the folder; what was not stays where it is. A file both the
    person and the move want waits aside and comes back as it was. `refs/nexgen/before-rollback` keeps the history left.
    """
    updater_tree.settle(u, engine_repo, state_dir)
    if not arrived(u, engine_repo, target.rev):
        return
    since = _where_it_arrived(u, engine_repo, target.rev)
    now = u._git(engine_repo, "rev-parse", "HEAD").stdout.strip()
    saved = u._lost_commits(engine_repo, previous, target=target.ref)
    to = previous
    if now != since:
        u._git(engine_repo, "update-ref", "refs/nexgen/before-rollback", now)
        to = updater_side.replayed(u, engine_repo, state_dir, saved[::-1], onto=previous, since=since)
    updater_tree.keep_aside(u, engine_repo, state_dir, updater_tree.in_the_way(u._git, engine_repo, to))
    try:
        moved = updater_tree.move(u, engine_repo, state_dir, ["reset", "--keep", to], to)
        if moved.returncode:
            raise UpdateError((moved.stderr or moved.stdout or "git reset failed").strip())
    finally:
        updater_tree.settle(u, engine_repo, state_dir)


def _where_it_arrived(u, engine_repo: Path, target_rev: str) -> str:
    """The commit the update itself put on the branch: the release, or the one that joined it to the person's work."""
    after = u._git(engine_repo, "rev-list", "--first-parent", "--ancestry-path", f"{target_rev}..HEAD").stdout.split()
    if not after:
        return target_rev
    parents = u._git(engine_repo, "rev-parse", f"{after[-1]}^@").stdout.split()
    return target_rev if parents[0] == target_rev else after[-1]


def _realign(
    u, exc: PostMergeError, *, entry: list[str], data_repo: Path, pin_file: Path | None, previous_label: str,
) -> list[str]:
    """Restores the pin and runs `nexgen sync` from the restored tree; what did not work, as notes."""
    notes: list[str] = []
    if pin_file:
        try:
            u._commit_split_pin(
                pin_file=pin_file, target_head=exc.previous_head, target=previous_label,
                data_repo=data_repo, entry=entry,
            )
        except UpdateError as pin_exc:
            notes.append(t("the engine pin was not restored: {pin_exc}", pin_exc=pin_exc))
    updater_pin.drop_unpublished_pins(data_repo)  # a push cut short, or refused twice, must leave nothing behind
    try:
        realigned = updater_exec.run_when_free(u, [*entry, "apply"], cwd=data_repo, capture=False)
    except (UpdateError, OSError) as apply_exc:
        notes.append(f"nexgen sync from the restored tree could not run ({type(apply_exc).__name__})")
    else:
        if realigned.returncode != 0:
            notes.append("nexgen sync from the restored tree also failed")
    return notes


def _say_rolled_back(
    exc: PostMergeError, target: update_channel.TargetPlan, previous_label: str, *, unattended: bool, cut_off: bool,
) -> None:
    if unattended:
        print(
            t("Rolled back to {previous_label}. Unattended updates will skip {label}; review it and run "
              "'nexgen update --target {value}' to try again.",
              previous_label=previous_label, label=target.label, value=target.label.removeprefix('v')),
            file=sys.stderr,
        )
    elif cut_off:
        print(t("Rolled back to {previous_label}; the update starts again from there.",
                previous_label=previous_label), file=sys.stderr)
    else:
        print(t(
            "Rolled back to {previous}: {reason}. {todo}", previous=previous_label,
            reason=updater_record.reason(exc.step, exc.cause), todo=updater_record.next_step(exc.step),
        ), file=sys.stderr)


def came_from_label(u, current: str, previous_head: str, *, release: bool) -> str:
    """Where a rollback goes back to: `vX.Y.Z` on stable, the short commit on a moving channel.

    `previous_label` (the parameter `u._roll_back` takes) is this string: on nightly
    channel a version number would name a release the machine was not running.
    """
    if release:
        return f"v{current}"
    return previous_head[:9] or current


def recover_failed_update(
    u,
    exc: PostMergeError,
    *,
    args: argparse.Namespace,
    entry: list[str],
    data_repo: Path,
    pin_file: Path | None,
    state_dir: Path,
    target: update_channel.TargetPlan,
    previous_label: str,
    report: Report,
) -> int:
    exc.step = (report.error or {}).get("step", "")
    code = u._roll_back(
        exc, entry=entry, data_repo=data_repo, pin_file=pin_file,
        state_dir=state_dir, target=target, previous_label=previous_label, unattended=args.unattended,
    )
    report.rolled_back = code == EXIT_ROLLED_BACK
    if args.unattended:
        return code
    # The exit code tells a wrapper "restored" from "half-new".
    return EXIT_ROLLBACK_FAILED if code == EXIT_ROLLBACK_FAILED else 1


def repair_cut_off_update(
    u,
    cut: dict[str, Any], *, entry: list[str], engine_repo: Path, data_repo: Path, state_dir: Path,
) -> int:
    """Puts in order what a cut-off update left half done. 0 when the run can go on.

    A folder cut while it was moving goes back to the version it left. An update that was already going back finishes
    doing that. One that had arrived is left where it is: `UpdateRun` runs the steps it still owes.
    """
    target = plan_of(cut)
    rev, step = target.rev, str(cut.get("step", "?"))
    print(t("The previous update to {target} was cut off at step '{step}': finishing what it left.", target=target.label, step=step))
    for repo in {engine_repo, data_repo}:
        updater_deadlocks.clear(u, repo, float(cut.get("at", 0)))
    updater_side.forget(u, engine_repo, state_dir)
    if step != "rollback":
        updater_tree.settle(u, engine_repo, state_dir)
        if arrived(u, engine_repo, rev):
            return 0
        if step == "merge":  # nothing was aligned with the new version yet
            updater_lock.clear_journal(state_dir)
            return 0
    exc = PostMergeError(f"the previous update to {target.label} was cut off", previous_head=str(cut.get("previous_head", "")), engine_repo=engine_repo)
    code = u._roll_back(
        exc, entry=entry, data_repo=data_repo, pin_file=Path(cut["pin_file"]) if cut.get("pin_file") else None, state_dir=state_dir,
        target=target, previous_label=str(cut.get("previous_label", "?")), unattended=False, cut_off=True,
    )
    if code != EXIT_ROLLED_BACK:
        return code
    updater_lock.clear_journal(state_dir)
    return 0


def plan_of(cut: dict[str, Any]) -> update_channel.TargetPlan:
    """The target of the update a journal tells of."""
    return update_channel.TargetPlan(
        channel=str(cut.get("target_channel", "stable")), ref=str(cut.get("target_ref", "")), rev=str(cut.get("target_rev", "")),
        version=str(cut.get("target_version", "")), label=str(cut.get("target_label", "?")), release=bool(cut.get("release", True)),
    )
