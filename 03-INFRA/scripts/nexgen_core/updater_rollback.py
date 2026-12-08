"""Going back when an update fails after the engine moved, and putting right an update that was cut off.

One job: the way back. It resets the engine to where it was, restores the pin, runs `nexgen sync` from the old tree
and says what happened. Each function takes the `updater` module's view first and calls back through it, so a test
that replaces `updater._run` or `_git` still replaces it; `updater.py` keeps the names as one-line wrappers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from nexgen_core import update_channel, updater_exec, updater_lock, updater_pin, updater_record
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
    print(f"The {'unattended ' if unattended else ''}update to {target.label} failed; going back to {previous_label}.", file=sys.stderr)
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
    """Resets the engine to where it was, under the host lock. False (and the by-hand command printed) when it cannot."""
    try:
        with host_mutation("nexgen-update-rollback", state_dir=state_dir, timeout=u.UPDATE_LOCK_WAIT_SECONDS):
            u._git(exc.engine_repo, "merge", "--abort", check=False)
            foreign = u._lost_commits(exc.engine_repo, exc.previous_head, target=target.ref)
            if foreign:
                raise UpdateError(f"{len(foreign)} commit(s) made on the engine during the update would be lost")
            u._git(exc.engine_repo, "reset", "--hard", exc.previous_head)
    except (LockTimeoutError, UpdateError, OSError) as rollback_exc:
        print(
            f"nexgen update: the rollback itself failed "
            f"({rollback_exc if isinstance(rollback_exc, UpdateError) else type(rollback_exc).__name__}). "
            f"The engine is left as it is. By hand:\n  git -C {exc.engine_repo} reset --hard {exc.previous_head}",
            file=sys.stderr,
        )
        return False
    return True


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
            notes.append(f"the engine pin was not restored: {pin_exc}")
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
            f"Rolled back to {previous_label}. Unattended updates will skip {target.label}; "
            f"review it and run 'nexgen update --target {target.label.removeprefix('v')}' to try again.",
            file=sys.stderr,
        )
    elif cut_off:
        print(f"Rolled back to {previous_label}; the update starts again from there.", file=sys.stderr)
    else:
        print(t(
            "Rolled back to {previous}: {reason}. {todo}", previous=previous_label,
            reason=updater_record.reason(exc.step, exc.cause), todo=updater_record.next_step(exc.step),
        ), file=sys.stderr)


def report_post_merge_error(u, exc: PostMergeError, pin_file: Path | None) -> int:
    print(f"nexgen update: ERROR: {exc}", file=sys.stderr)
    print(
        "The automatic rollback could not be completed. The recoverable rollback by hand is:\n"
        f"  git -C {exc.engine_repo} reset --hard {exc.previous_head}",
        file=sys.stderr,
    )
    print(
        t(
            "Resetting the engine is only half the recovery: generated configs and views "
            "may already be half-new. Re-run provisioning from the restored tree afterwards:\n"
            "  python3 {entry} apply\n"
            "  nexgen doctor --summary",
            entry=f"{exc.engine_repo}/03-INFRA/scripts/nexgen_core/cli/__init__.py",
        ),
        file=sys.stderr,
    )
    if pin_file:
        print(
            "If 99-INDEX/ENGINE-PIN.txt moved, realign it to the same commit "
            "through nexgen vault push before running nexgen sync again.",
            file=sys.stderr,
        )
    return 1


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
    if code == EXIT_ROLLBACK_FAILED:
        # The rollback could not be finished, so the person needs the full
        # manual recovery, which is what this path printed before. The exit
        # code says so too: a wrapper must tell "restored" from "half-new".
        u._report_post_merge_error(exc, pin_file)
        return EXIT_ROLLBACK_FAILED
    return 1


def repair_cut_off_update(
    u,
    cut: dict[str, Any], *, entry: list[str], engine_repo: Path, data_repo: Path, state_dir: Path,
) -> int:
    """Puts the machine back on the version a cut-off update started from. 0 when it is whole again.

    The previous run died between two steps, so the engine may be on the new tree with nothing applied. The only
    state this run can vouch for is the old one: it goes back there, and the update then starts again, clean.
    """
    label, previous = str(cut.get("target_label", "?")), str(cut.get("previous_label", "?"))
    print(t(
        "The previous update to {target} was cut off at step '{step}': putting the machine back on {previous} first.",
        target=label, step=cut.get("step", "?"), previous=previous,
    ))
    target = update_channel.TargetPlan(
        channel=str(cut.get("target_channel", "stable")), ref=str(cut.get("target_ref", "")), rev=str(cut.get("target_rev", "")),
        version=str(cut.get("target_version", "")), label=label, release=bool(cut.get("release", True)),
    )
    exc = PostMergeError(f"the previous update to {label} was cut off", previous_head=str(cut.get("previous_head", "")), engine_repo=engine_repo)
    pin = Path(cut["pin_file"]) if cut.get("pin_file") else None
    code = u._roll_back(
        exc, entry=entry, data_repo=data_repo, pin_file=pin, state_dir=state_dir, target=target,
        previous_label=previous, unattended=False, cut_off=True,
    )
    if code == EXIT_ROLLED_BACK:
        updater_lock.clear_journal(state_dir)
        return 0
    return code
