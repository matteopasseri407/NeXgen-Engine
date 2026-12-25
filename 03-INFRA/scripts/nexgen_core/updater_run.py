"""One run of `nexgen update`, step by step.

One job: the order of an update. Prepare, look, plan, ask, check the machine, merge, pin, apply, rebuild, check
again, finish; and, when a step fails, the way each kind of failure ends. The steps keep their numbers and names, and
the journal is written before the engine moves. Everything the run calls on the `updater` module goes through its
view, so a test that replaces `updater._run`, `_doctor` or `_confirm` still replaces it here.
"""
from __future__ import annotations

import argparse
import contextlib
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nexgen_core import keyboard, update_channel, update_window, updater_checks, updater_exec, updater_finish, updater_lock
from nexgen_core import updater_deadlocks, updater_pin, updater_record, updater_rollback, updater_side, updater_steps
from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.lock import EXIT_BUSY_MANUAL
from nexgen_core.marks import safe_text
from nexgen_core.updater_errors import (
    EXIT_REFUSED, EXIT_ROLLBACK_FAILED, ConfirmationNeeded, LockBusy, PostMergeError, UpdateError, UpdateRefused,
)
from nexgen_core.updater_merge import Mutation
from nexgen_core.updater_steps import Report, StepLog


class UpdateRun:
    """The state of one run, and one method per step."""

    def __init__(self, u, args: argparse.Namespace, env: dict[str, str], input_fn: Callable[[str], str], report: Report):
        self.u, self.args, self.env, self.input_fn, self.report = u, args, env, input_fn, report
        self.mutation = Mutation()
        self.holding = contextlib.ExitStack()
        self.engine_repo: Path | None = None
        self.data_repo: Path | None = None
        self.state_dir: Path | None = None
        self.pin_file: Path | None = None
        self.entry: list[str] = []
        self.split_topology = False
        self.current = ""
        self.target: Any = None
        self.log: StepLog | None = None
        self.merge_mode = ""
        self.previous_head = ""
        self.nothing_to_install = False
        #: What went wrong after the engine moved, for the record.
        self.failure: PostMergeError | None = None

    def run(self) -> int:
        """`report` is filled as it goes, whatever the outcome, and every attempt leaves its record."""
        code = self._run_to_an_end()
        updater_record.remember(self, code)
        return code

    def _run_to_an_end(self) -> int:
        try:
            return self._steps()
        except update_channel.ChannelError as exc:
            return self._channel_refused(exc)
        except (UpdateError, OSError, UnicodeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            return self._failed(exc)
        except updater_lock.AlreadyRunning as busy:
            return self._someone_else_is_updating(busy)
        finally:
            self.holding.close()

    # -- the steps, in order --------------------------------------------------------------------------------

    def _steps(self) -> int:
        u = self.u
        self._prepare()
        stopped = self._journal_and_lock()
        if stopped is not None:
            return stopped
        cut = {} if self.args.check else updater_lock.read_journal(self.state_dir)
        if cut:
            return self._go_on(cut)
        channel = update_channel.resolve_channel(self.args.channel, self.state_dir, vault_data=self.data_repo)
        # Before anything is fetched or judged: an automatic update onto a moving
        # branch has no business running while the machine is in use.
        if update_window.defer_if_busy(unattended=self.args.unattended, channel=channel, state_dir=self.state_dir):
            return 0
        verdict, stopped = self._fetch(channel)
        if stopped is not None:
            # Already installed is not the same as already aligned: a cut-off update leaves the second half undone.
            return updater_finish.finish_alignment(self) if self.nothing_to_install else stopped
        if self.args.check:
            print("\n" + t("Check only. No installed files or branch were changed."))
            return 0
        u._gate_on_signature(self.args, self.target, verdict)
        u._assert_mergeable(self.engine_repo, self.state_dir, self.target.ref, split_topology=self.split_topology)
        stopped = self._plan_and_confirm()
        if stopped is not None:
            return stopped
        if self.pin_file:
            updater_pin.align_vault(self.data_repo)  # first: the doctor measures the aligned Vault
        self._doctor_before()
        if not self._merge():
            return 0
        return self._after_the_merge()

    def _go_on(self, cut: dict[str, Any]) -> int:
        """The new version is in place and a cut-off run never aligned the machine with it: the steps it still owes.

        Nothing in the engine's folder moves, so what the person wrote since is not touched; if a step fails, the way
        back starts from the version that run had left.
        """
        self.target = updater_rollback.plan_of(cut)
        self.mutation.previous_head, self.mutation.started, self.mutation.journaled = str(cut.get("previous_head", "")), True, True
        self.mutation.fails_before = cut.get("fails_before")
        self.previous_head = self.report.previous_commit = self.mutation.previous_head
        self.current = str(cut.get("previous_label", "?")).removeprefix("v")
        self.report.from_version, self.report.available = str(cut.get("previous_label", "?")), True
        self.pin_file = Path(cut["pin_file"]) if cut.get("pin_file") else None
        self.log.total = 4 if self.pin_file else 3
        return self._after_the_merge()

    def _after_the_merge(self) -> int:
        self._pin()
        self._apply()
        self._deploy()
        post_fail = self._doctor_after()
        self._finish(post_fail)
        return 0

    def _prepare(self) -> None:
        u = self.u
        self.engine_repo, self.data_repo = u.resolve_repositories(self.env)
        self.entry = u._tree_entry(self.engine_repo)
        self.split_topology = self.data_repo != self.engine_repo
        self.state_dir = u._state_dir(self.env)
        cut = {} if self.args.check else updater_lock.read_journal(self.state_dir)
        # A move cut half way may have left no VERSION to read: it is read again once the folder is in order.
        self.current = str(cut["previous_label"]).removeprefix("v") if cut.get("previous_label") else u._current_version(self.engine_repo)
        self.report.from_version = f"v{self.current}"
        self.log = StepLog(
            self.report, total=1 if self.args.check else (7 if self.split_topology else 6), environ=self.env,
            on_start=lambda name: updater_lock.mark_step(self.state_dir, name),
        )

    def _journal_and_lock(self) -> int | None:
        """A cut-off update left a journal: say so (`--check`) or put the folder in order first. Non-None ends the run."""
        u = self.u
        if self.args.check and updater_lock.read_journal(self.state_dir):
            print(t("A previous update was cut off: 'nexgen update --yes' finishes it."))
        if self.args.check:
            return None
        # One update at a time on this machine, the hourly beat's included.
        left_behind = self.holding.enter_context(updater_lock.exclusive(self.state_dir))
        cut = updater_lock.read_journal(self.state_dir)
        if cut:
            self.report.to_version = str(cut.get("target_label", ""))
            repaired = u._repair_cut_off_update(
                cut, entry=self.entry, engine_repo=self.engine_repo, data_repo=self.data_repo, state_dir=self.state_dir,
            )
            if repaired:
                return repaired
            self.current = u._current_version(self.engine_repo)
            self.report.from_version = f"v{self.current}"
        elif left_behind:
            for repo in {self.engine_repo, self.data_repo}:
                updater_deadlocks.clear(u, repo, float(left_behind.get("started", 0)))
            updater_side.forget(u, self.engine_repo, self.state_dir)
            print(t("The previous update (pid {pid}) ended without finishing; nothing was left half done.", pid=left_behind.get("pid", "?")))
        return None

    def _fetch(self, channel: str):
        """Step 1: read the release list and its notes. Returns the signature verdict and, when the run ends here, its code."""
        u, args = self.u, self.args
        with self.log.step("fetch", t("Reading the release list and its notes")):
            self.target = update_channel.plan_target(
                self.engine_repo, self.state_dir, channel=channel, requested=args.target, vault_data=self.data_repo,
            )
            self.report.to_version = self.target.label
            u._announce(self.engine_repo, self.data_repo, self.current, self.target)
            if u._stop_if_settled(self.engine_repo, self.current, self.target, args, self.state_dir):
                self.nothing_to_install = True
                return None, 0
            self.report.available = True

            u._enforce_ceiling(args, self.target, self.current, self.state_dir)
            if args.unattended and u._rolled_back_before(self.state_dir, self.target.ref):
                return None, 0
            return u._present_notes(self.engine_repo, self.current, self.target, self.report), None

    def _plan_and_confirm(self) -> int | None:
        """Prints the plan and asks for the yes. Non-None ends the run (a cancel is 0)."""
        u, args = self.u, self.args
        pin_candidate = self.data_repo / "99-INDEX" / "ENGINE-PIN.txt"
        # In a split topology the pin is this machine's migration record:
        # create it when missing instead of silently leaving the fleet
        # unpinned (a "success" that diverges the next alignment).
        self.pin_file = pin_candidate if self.split_topology else None
        print("\n" + t("Plan:"))
        self.merge_mode = "--ff-only" if self.split_topology else "--no-edit"
        print(t("  1. git merge {merge_mode} {label}", merge_mode=self.merge_mode, label=self.target.label))
        step = 2
        if self.pin_file:
            print(t("  {step}. update 99-INDEX/ENGINE-PIN.txt through nexgen vault push", step=step))
            step += 1
        print(t("  {step}. nexgen sync", step=step))
        step += 1
        print(t("  {step}. nexgen doctor --summary", step=step))

        if not (args.yes or args.unattended) and self.input_fn is keyboard.ask and not keyboard.present():
            raise ConfirmationNeeded(
                "no keyboard to ask for a yes: review the plan above, then run 'nexgen update --yes' to install it"
            )
        if not (args.yes or args.unattended) and not u._confirm(self.input_fn, current=self.current, target=self.target.label):
            print(t("Update cancelled. No installed files or branch were changed."))
            return 0
        return None

    def _doctor_before(self) -> None:
        u = self.u
        with self.log.step("doctor-before", t("Checking the machine before the update")):
            before = u._doctor(self.entry, data_repo=self.data_repo)
            u._readable(before, label="pre-upgrade")
            self.report.doctor["before"] = u._doctor_counts(before)
        self.mutation.fails_before = before[0]

    def _merge(self) -> bool:
        """Step 3. False when an unattended run gave the lock up to another sync and changed nothing."""
        u = self.u
        with self.log.step("merge", t("Installing {target}", target=self.target.label)):
            merged = u._merge_step(
                args=self.args, engine_repo=self.engine_repo, state_dir=self.state_dir,
                target=self.target, split_topology=self.split_topology, merge_mode=self.merge_mode, mutation=self.mutation,
                current=self.current, pin_file=self.pin_file,
            )
        if merged is None:
            return False
        self.previous_head = self.mutation.previous_head
        self.report.previous_commit = self.previous_head
        if merged:
            print(merged.rstrip())
        return True

    def _after_merge_error(self, message: str, *, cause: str = "") -> PostMergeError:
        error = PostMergeError(message, previous_head=self.previous_head, engine_repo=self.engine_repo)
        error.cause = cause
        return error

    def _pin(self) -> None:
        if not self.pin_file:
            return
        with self.log.step("pin", t("Publishing the engine pin")):
            try:
                self.u._commit_split_pin(
                    pin_file=self.pin_file, target_head=self.target.rev, target=self.target.label,
                    data_repo=self.data_repo, entry=self.entry,
                )
            except UpdateError as exc:
                if isinstance(exc, updater_pin.PinNotPublished):
                    self.pin_file = None  # the pin never moved: the rollback has nothing to restore
                raise self._after_merge_error(
                    f"engine tag merged, but the private engine pin was not published: {exc}",
                    cause=getattr(exc, "cause", "") or updater_record.cause_of(str(exc)),
                ) from exc

    def _apply(self) -> None:
        with self.log.step("apply", t("Aligning this machine with {target} (nexgen sync)", target=self.target.label)):
            # Captured and printed back: what `nexgen sync` said is the only account of why it failed.
            provision = updater_exec.run_when_free(self.u, [*self.entry, "apply"], cwd=self.data_repo, capture=True)
            said = "\n".join(part.rstrip() for part in (provision.stdout, provision.stderr) if part)
            if said:
                print(safe_text(said))
            if provision.returncode != 0:
                raise self._after_merge_error("engine tag merged, but nexgen sync failed", cause=updater_record.cause_of(said))

    def _deploy(self) -> None:
        # The server half of a Cloud-Server install moves with the engine: the
        # stack under 03-INFRA/deploy/ was built from the tree that just moved,
        # and the final doctor measures that gap. Undone with the update, whole.
        with self.log.step("deploy", t("Rebuilding the server stacks this release moved")):
            try:
                self.u._redeploy_stacks(
                    engine_repo=self.engine_repo, data_repo=self.data_repo, state_dir=self.state_dir,
                    previous_head=self.previous_head, target=self.target,
                )
            except (OSError, subprocess.SubprocessError, NexgenError) as exc:
                raise self._after_merge_error(f"engine tag merged, but a deployed stack did not rebuild: {exc}") from exc

    def _doctor_after(self) -> int | None:
        u = self.u
        with self.log.step("doctor-after", t("Checking the machine after the update")):
            after = u._doctor(self.entry, data_repo=self.data_repo)
            try:
                u._readable(after, label="final")
            except UpdateError as exc:
                raise self._after_merge_error(f"engine tag merged, but the {exc}") from exc
            self.report.doctor["after"] = u._doctor_counts(after)
            post_fail = after[0]
            fails_before = self.mutation.fails_before
            if fails_before is not None and post_fail is not None and post_fail > fails_before:
                raise self._after_merge_error(
                    f"final doctor introduced new failures: before={fails_before}, after={post_fail}",
                    cause=updater_record.cause_of(updater_checks.first_problem(u, self.entry, data_repo=self.data_repo)),
                )
        return post_fail

    def _finish(self, post_fail: int | None) -> None:
        u = self.u
        installed = u._current_version(self.engine_repo)
        if installed != self.target.version:
            raise self._after_merge_error(f"VERSION is {installed}, expected {self.target.version}")
        u._clear_rejected(self.state_dir)
        u._remember_channel(self.state_dir, self.target.channel)
        updater_lock.clear_journal(self.state_dir)
        updater_finish.record_aligned(self.state_dir, installed)
        self.report.updated = True
        u._report_success(self.report, self.target, post_fail)

    # -- the ways a run ends badly ----------------------------------------------------------------------------

    def _channel_refused(self, exc: update_channel.ChannelError) -> int:
        # A channel that cannot answer, or that answered "nothing installable",
        # is a refusal this machine's owner can act on, not a crash. Only a
        # release this install cannot trust keeps exit 70, which the heartbeat
        # turns into an alert: a commit still waiting for its gates or its
        # signature comes back every hour and must stay quiet.
        print(f"nexgen update: ERROR: {exc}", file=sys.stderr)
        updater_steps.record_failure(self.report, exc, "fetch")
        loud = isinstance(exc, update_channel.ChannelRefused) and not isinstance(exc, update_channel.ChannelNotProved)
        return EXIT_REFUSED if loud else 1

    def _failed(self, exc: BaseException) -> int:
        u, mutation = self.u, self.mutation
        safe_error = exc if isinstance(exc, UpdateError) else UpdateError(f"update operation failed ({type(exc).__name__})")
        updater_steps.record_failure(self.report, safe_error, "preflight")
        if mutation.started and mutation.previous_head and self.engine_repo is not None:
            interrupted = exc if isinstance(exc, PostMergeError) else PostMergeError(
                f"update interrupted after the merge was started: {safe_error}",
                previous_head=mutation.previous_head, engine_repo=self.engine_repo,
            )
            interrupted.cause = interrupted.cause or updater_record.cause_of(str(safe_error))
            self.failure = interrupted
            code = u._recover_failed_update(
                interrupted, args=self.args, entry=self.entry, data_repo=self.data_repo, pin_file=self.pin_file,
                state_dir=self.state_dir, target=self.target, report=self.report,
                previous_label=u._came_from_label(self.current, mutation.previous_head, release=self.target.release),
            )
            if code != EXIT_ROLLBACK_FAILED:
                updater_lock.clear_journal(self.state_dir)
            return code
        if mutation.journaled:
            updater_lock.clear_journal(self.state_dir)  # the merge failed cleanly: nothing moved, nothing to repair
        if isinstance(exc, KeyboardInterrupt):
            print("nexgen update: interrupted before anything was changed.", file=sys.stderr)
            return 130
        print(f"nexgen update: ERROR: {safe_error}", file=sys.stderr)
        return exc.exit_code if isinstance(exc, (UpdateRefused, ConfirmationNeeded, LockBusy)) else 1

    def _someone_else_is_updating(self, busy: updater_lock.AlreadyRunning) -> int:
        # The hourly beat meets a manual update (or the other way round): the second one steps aside at once.
        print(f"nexgen update: {busy}", file=sys.stderr)
        self.report.error = {"step": "lock", "message": str(busy), "remedy": t("Wait for the running update to finish, then run it again.")}
        return 0 if self.args.unattended else EXIT_BUSY_MANUAL
