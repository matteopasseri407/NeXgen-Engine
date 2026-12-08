#!/usr/bin/env python3
# nexgen: one-job reason="move this machine between engine trees: prove the target, merge it, and undo the move if the machine fails its own checks"
"""Deliberate, cross-platform NeXgen Engine release updater (v2).

The command updates only to a released semantic-version tag. It never stashes
or commits user-authored data and never checks out a detached HEAD. If an
update fails after the engine moved, it goes back to the previous head and
re-applies the old tree, interactive or not. In a split install it may commit
the mechanical engine pin, and only that exact file, through ``vault-push``. A
dirty engine or data repository stops the update before the engine ref moves.

``--unattended`` is the one behaviour change from that interactive contract:
it skips the confirmation prompt the way ``--yes`` does, but caps how large a
jump it will take without a human reading the release notes first. The
ceiling defaults to the smallest possible jump -- a patch release, same major
and minor -- because a machine that changes its own behaviour overnight
changed it without anyone choosing that. A minor or major release is refused
with the interactive command to run by hand; the interactive path itself is
unchanged and still has no ceiling.

The release tag is verified against the trust anchor shipped in the *installed*
tree (see ``release_trust``). A signature that is wrong or made by a key the
install does not pin stops the update in every mode. A release that cannot be
verified at all (no signature, no anchor, no gpg) is shown with a warning and
left to the person at the prompt, but ``--unattended`` refuses it: nobody is
there to read the warning, and an unattended update is exactly the path a
stolen push token would use.

Two more rules apply to the merge itself. It happens under the host lock, the
one every path that changes this machine takes, so it can no longer run in the
middle of a guard cycle. And an update that fails after the engine
moved is undone on the spot, by either path: the machine goes back to the
version that worked. An *unattended* failure also remembers the release as
rejected, so the next beat does not retry it every hour, and the beat raises an
alert from the exit code.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import keyboard  # noqa: E402
from nexgen_core.files import atomic_write_text  # noqa: E402
from nexgen_core.updater_errors import (  # noqa: E402,F401
    EXIT_NEEDS_CONFIRMATION, EXIT_REFUSED, EXIT_ROLLBACK_FAILED, EXIT_ROLLED_BACK, ConfirmationNeeded, LockBusy, PostMergeError,
    StepTimeout, UpdateError, UpdateRefused,
)
from nexgen_core.updater_view import ModuleView  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_core.release_trust import TagVerdict, verify_release_tag  # noqa: E402,F401  (tests replace verify_release_tag here)
from nexgen_core import update_channel, updater_checks, updater_cli, updater_exec, updater_memory, updater_merge, updater_pin, updater_plan, updater_repo, updater_rollback, updater_run, updater_steps  # noqa: E402
from nexgen_core.updater_steps import Report  # noqa: E402

CHANGELOG_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\].*$", re.MULTILINE)
logger = logging.getLogger("nexgen.update")
GIT_TIMEOUT_SECONDS = 120.0
COMMAND_TIMEOUT_SECONDS = 600.0
#: How long the merge waits for a running guard cycle before giving up.
UPDATE_LOCK_WAIT_SECONDS = 120.0
#: Seconds to wait before each new attempt at a merge that a program holding a file of the engine refused.
MERGE_RETRY_SECONDS = (2.0, 5.0, 10.0)
#: Only Windows refuses to replace a file another process has open.
REFUSES_OPEN_FILES = os.name == "nt"
REJECTED_FILE = "update-rejected.json"
#: This machine's own unattended ceiling, written by --set-unattended-ceiling.
CEILING_FILE = "update-unattended-ceiling"
CEILINGS = ("patch", "minor")
#: What the code moved out of this module calls back into, so a replaced name here is replaced for it too.
_host = ModuleView(globals())


def _tree_entry(engine_repo: Path) -> list[str]:
    return updater_repo.tree_entry(_host, engine_repo)


def _run(
    args: Sequence[str],
    *,
    cwd: Path,
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    own = GIT_TIMEOUT_SECONDS if args and args[0] == "git" else COMMAND_TIMEOUT_SECONDS
    timeout = updater_steps.active_limit() or own * updater_steps.timeout_scale()
    return updater_exec.run_command(args, cwd=cwd, check=check, capture=capture, timeout=timeout, no_window=no_window_kwargs())


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return _run(["git", "-C", str(repo), *args], cwd=repo, check=check)


def _git_root(candidate: Path, *, label: str) -> Path:
    return updater_repo.git_root(_host, candidate, label=label)


def resolve_repositories(environ: Mapping[str, str]) -> tuple[Path, Path]:
    return updater_repo.resolve_repositories(_host, environ, script=Path(__file__))


_current_version = updater_repo.current_version


def _changelog_between(engine_repo: Path, current: str, target: str) -> str:
    return updater_repo.changelog_between(_host, engine_repo, current, target)


def _assert_clean(repo: Path, *, label: str) -> None:
    return updater_repo.assert_clean(_host, repo, label=label)


def _assert_attached_branch(engine_repo: Path) -> None:
    return updater_repo.assert_attached_branch(_host, engine_repo)


def _is_ancestor(engine_repo: Path, target: str) -> bool:
    return updater_repo.is_ancestor(_host, engine_repo, target)


def _assert_fast_forward(engine_repo: Path, target: str) -> None:
    return updater_repo.assert_fast_forward(_host, engine_repo, target)


def _assert_merge_identity(engine_repo: Path) -> None:
    return updater_repo.assert_merge_identity(_host, engine_repo)


def _commit_split_pin(*, pin_file: Path, target_head: str, target: str, data_repo: Path, entry: list[str]) -> None:
    return updater_pin.commit_split_pin(_host, pin_file=pin_file, target_head=target_head, target=target, data_repo=data_repo, entry=entry)


def _release_verdict(engine_repo: Path, target: str) -> TagVerdict:
    return updater_repo.release_verdict(_host, engine_repo, target)


def _state_dir(env: Mapping[str, str]) -> Path:
    return updater_memory.state_dir(_host, env)


def _read_rejected(state_dir: Path) -> dict[str, Any]:
    return updater_memory.read_rejected(_host, state_dir)


def _record_rejected(state_dir: Path, target: str, reason: str) -> None:
    return updater_memory.record_rejected(_host, state_dir, target, reason)


def _clear_rejected(state_dir: Path) -> None:
    return updater_memory.clear_rejected(_host, state_dir)


def _read_ceiling(state_dir: Path) -> str:
    return updater_memory.read_ceiling(_host, state_dir)


def _assert_mergeable(engine_repo: Path, data_repo: Path, target: str, *, split_topology: bool) -> None:
    return updater_repo.assert_mergeable(_host, engine_repo, data_repo, target, split_topology=split_topology)


def _lost_commits(engine_repo: Path, previous_head: str, *, target: str) -> list[str]:
    return updater_repo.lost_commits(_host, engine_repo, previous_head, target=target)


def _roll_back(exc: PostMergeError, *, entry: list[str], data_repo: Path, pin_file: Path | None, state_dir: Path, target: update_channel.TargetPlan, previous_label: str, unattended: bool, cut_off: bool = False) -> int:
    return updater_rollback.roll_back(_host, exc, entry=entry, data_repo=data_repo, pin_file=pin_file, state_dir=state_dir, target=target, previous_label=previous_label, unattended=unattended, cut_off=cut_off)


def _doctor(entry: list[str], *, data_repo: Path) -> tuple[int | None, int]:
    return updater_checks.doctor(_host, entry, data_repo=data_repo)


def _assert_within_unattended_ceiling(current: str, target: str, ceiling: str = 'patch') -> None:
    return updater_memory.assert_within_unattended_ceiling(_host, current, target, ceiling)


def _confirm(input_fn: Callable[[str], str], *, current: str, target: str) -> bool:
    return updater_plan.confirm(_host, input_fn, current=current, target=target)


def build_parser() -> argparse.ArgumentParser:
    return updater_cli.build_parser(_host)


def _report_post_merge_error(exc: PostMergeError, pin_file: Path | None) -> int:
    return updater_rollback.report_post_merge_error(_host, exc, pin_file)


def _came_from_label(current: str, previous_head: str, *, release: bool) -> str:
    return updater_rollback.came_from_label(_host, current, previous_head, release=release)


def _recover_failed_update(exc: PostMergeError, *, args: argparse.Namespace, entry: list[str], data_repo: Path, pin_file: Path | None, state_dir: Path, target: update_channel.TargetPlan, previous_label: str, report: Report) -> int:
    return updater_rollback.recover_failed_update(_host, exc, args=args, entry=entry, data_repo=data_repo, pin_file=pin_file, state_dir=state_dir, target=target, previous_label=previous_label, report=report)


def _announce(engine_repo: Path, data_repo: Path, current: str, target: update_channel.TargetPlan) -> None:
    return updater_plan.announce(_host, engine_repo, data_repo, current, target)


def _settled(engine_repo: Path, current: str, target: update_channel.TargetPlan, *, requested: str | None) -> bool:
    return updater_plan.settled(_host, engine_repo, current, target, requested=requested)


def _present_notes(engine_repo: Path, current: str, target: update_channel.TargetPlan, report: Report) -> TagVerdict:
    return updater_plan.present_notes(_host, engine_repo, current, target, report)


def _remember_channel(state_dir: Path, channel: str) -> None:
    return updater_memory.remember_channel(_host, state_dir, channel)


def _gate_on_signature(args: argparse.Namespace, target: update_channel.TargetPlan, verdict: TagVerdict) -> None:
    return updater_plan.gate_on_signature(_host, args, target, verdict)


def _enforce_ceiling(args: argparse.Namespace, target: update_channel.TargetPlan, current: str, state_dir: Path) -> None:
    return updater_plan.enforce_ceiling(_host, args, target, current, state_dir)


def _stop_if_settled(engine_repo: Path, current: str, target: update_channel.TargetPlan, args: argparse.Namespace, state_dir: Path) -> bool:
    return updater_plan.stop_if_settled(_host, engine_repo, current, target, args, state_dir)


def _rolled_back_before(state_dir: Path, target: str) -> bool:
    return updater_memory.rolled_back_before(_host, state_dir, target)


def _report_success(report: Report, target: update_channel.TargetPlan, post_fail: int | None) -> None:
    return updater_checks.report_success(_host, report, target, post_fail)


def _redeploy_stacks(*, engine_repo: Path, data_repo: Path, state_dir: Path, previous_head: str, target: update_channel.TargetPlan) -> list[str]:
    return updater_checks.redeploy_stacks(_host, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir, previous_head=previous_head, target=target)


def _line_buffered() -> None:
    """Every line reaches a pipe as it is printed: a reader that relays this to a phone sees where the update is."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(line_buffering=True)


DoctorOutcome = updater_checks.DoctorOutcome


def _doctor_counts(outcome: tuple) -> dict[str, int | None]:
    return updater_checks.doctor_counts(_host, outcome)


def _readable(outcome: tuple, *, label: str) -> None:
    return updater_checks.readable(_host, outcome, label=label)


_Mutation = updater_merge.Mutation


def _file_in_use(merge: subprocess.CompletedProcess[str]) -> bool:
    return updater_merge.file_in_use(_host, merge)


def _merge_waiting_for_files(engine_repo: Path, merge_mode: str, target: update_channel.TargetPlan, previous_head: str):
    return updater_merge.merge_waiting_for_files(_host, engine_repo, merge_mode, target, previous_head)


def _merge_step(*, args: argparse.Namespace, engine_repo: Path, data_repo: Path, state_dir: Path, target: update_channel.TargetPlan, split_topology: bool, merge_mode: str, mutation: _Mutation, current: str, pin_file: Path | None) -> str | None:
    return updater_merge.merge_step(_host, args=args, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir, target=target, split_topology=split_topology, merge_mode=merge_mode, mutation=mutation, current=current, pin_file=pin_file)


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    input_fn: Callable[[str], str] = keyboard.ask,
) -> int:
    args = build_parser().parse_args(argv)
    env = dict(os.environ if environ is None else environ)
    _line_buffered()
    if args.set_unattended_ceiling:
        state_dir = _state_dir(env)
        state_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(state_dir / CEILING_FILE, args.set_unattended_ceiling + "\n")
        print(f"Unattended updates on this machine now take up to a {args.set_unattended_ceiling} release.")
        return 0
    report = Report()
    if not args.json:
        return _update(args, env, input_fn, report)
    token = updater_steps.json_mode.set(True)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            code = _update(args, env, input_fn, report)
    finally:
        updater_steps.json_mode.reset(token)
    print(json.dumps(report.as_json(), ensure_ascii=False), flush=True)
    return code


def _repair_cut_off_update(cut: dict[str, Any], *, entry: list[str], engine_repo: Path, data_repo: Path, state_dir: Path) -> int:
    return updater_rollback.repair_cut_off_update(_host, cut, entry=entry, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir)


def _update(args: argparse.Namespace, env: dict[str, str], input_fn: Callable[[str], str], report: Report) -> int:
    """One update run, step by step (see `updater_run.UpdateRun`)."""
    return updater_run.UpdateRun(_host, args, env, input_fn, report).run()


class EngineUpdater:
    """Support class for invoking the updater programmatically."""

    @staticmethod
    def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
        return main(argv, **kwargs)

    @staticmethod
    def check_updates() -> tuple[bool, str, str]:
        """Checks whether new released versions exist, without applying them.

        Raises on failure (offline, broken remote, missing ref): callers must
        show that, never a quiet "no update" that leaves the machine behind.
        """
        engine_repo, _ = resolve_repositories(os.environ)
        curr = _current_version(engine_repo)
        tags = update_channel.released_tags(engine_repo)
        if tags:
            latest = tags[0].removeprefix("v")
            has_up = update_channel.version_tuple(latest) > update_channel.version_tuple(curr)
            return has_up, f"v{curr}", f"v{latest}"
        return False, f"v{curr}", f"v{curr}"


if __name__ == "__main__":
    raise SystemExit(main())
