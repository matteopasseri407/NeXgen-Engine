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
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.errors import NexgenError  # noqa: E402
from nexgen_core.files import atomic_write_text  # noqa: E402
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.lock import EXIT_BUSY_MANUAL, LockTimeoutError, host_mutation  # noqa: E402
from nexgen_core.paths import resolve_home, resolve_state_dir  # noqa: E402
from nexgen_core.processes import force_stop_process_tree, no_window_kwargs  # noqa: E402
from nexgen_core.release_trust import BAD, UNTRUSTED, TagVerdict, verify_release_tag  # noqa: E402
from nexgen_core import update_channel, update_window, updater_lock, updater_steps  # noqa: E402
from nexgen_core.updater_steps import Report, StepLog  # noqa: E402

CHANGELOG_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\].*$", re.MULTILINE)
logger = logging.getLogger("nexgen.update")
GIT_TIMEOUT_SECONDS = 120.0
COMMAND_TIMEOUT_SECONDS = 600.0
#: How long the merge waits for a running guard cycle before giving up.
UPDATE_LOCK_WAIT_SECONDS = 120.0
#: Exit codes the heartbeat turns into alerts. 0 and 1 keep their old meaning.
EXIT_REFUSED = 70
EXIT_ROLLED_BACK = 71
EXIT_ROLLBACK_FAILED = 72
#: Asked for a yes with no keyboard to give it: a bot reads this and reruns with --yes.
EXIT_NEEDS_CONFIRMATION = 2
#: Seconds to wait before each new attempt at a merge that a program holding a file of the engine refused.
MERGE_RETRY_SECONDS = (2.0, 5.0, 10.0)
#: Only Windows refuses to replace a file another process has open.
REFUSES_OPEN_FILES = os.name == "nt"
REJECTED_FILE = "update-rejected.json"
#: This machine's own unattended ceiling, written by --set-unattended-ceiling.
CEILING_FILE = "update-unattended-ceiling"
CEILINGS = ("patch", "minor")


class UpdateError(NexgenError, RuntimeError):
    """A safe, actionable update failure."""


class UpdateRefused(UpdateError):
    """The release signature is wrong, or made by a key this install does not pin."""

    exit_code = EXIT_REFUSED


class StepTimeout(UpdateError):
    """A command ran past the limit of its step and was stopped; `waited` is how long it was given."""

    def __init__(self, message: str, *, waited: float):
        super().__init__(message)
        self.waited = waited


class ConfirmationNeeded(UpdateError):
    """The update needs a yes and there is no keyboard to give it."""

    exit_code = EXIT_NEEDS_CONFIRMATION
    step = "confirm"
    remedy = "Run 'nexgen update --yes' to install the update the plan above describes."


class LockBusy(UpdateError):
    """Another sync holds the host lock: the manual update gives up with the code a wrapper retries on."""

    exit_code = EXIT_BUSY_MANUAL


class PostMergeError(UpdateError):
    """An update mutation began and recovery needs the previous engine ref."""

    def __init__(self, message: str, *, previous_head: str, engine_repo: Path):
        super().__init__(message)
        self.previous_head = previous_head
        self.engine_repo = engine_repo


def _tree_entry(engine_repo: Path) -> list[str]:
    """The merged tree's own front door: the interpreter plus the CLI
    dispatcher living inside the checkout being installed.

    Post-merge provisioning (apply, doctor, vault push) goes through this
    and never through a PATH shim. That is what makes deleting the
    transitional `.sh`/`.ps1` launchers safe in a single release: after the
    merge removes them, a PATH lookup could dangle on a dead symlink, while
    this path is the package itself -- if it is missing the tree is corrupt
    and the update fails closed before anything moves.
    """
    entry = engine_repo / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py"
    if not entry.is_file():
        raise UpdateError(f"engine checkout is missing its command entry: {entry}")
    return [sys.executable, str(entry)]


def _run(
    args: Sequence[str],
    *,
    cwd: Path,
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    own = GIT_TIMEOUT_SECONDS if args and args[0] == "git" else COMMAND_TIMEOUT_SECONDS
    timeout = updater_steps.active_limit() or own * updater_steps.timeout_scale()
    env = {**os.environ, **update_channel.NONINTERACTIVE_ENV}
    if args and args[0] == "git":
        env["LANGUAGE"] = "en"  # git's own messages are matched below ("unable to unlink"), whatever the person's language
    try:
        proc = subprocess.Popen(
            list(args), cwd=str(cwd), text=True, encoding="utf-8", errors="replace",
            # Nobody types into an update: a child that asks (a passphrase, a password) sees the end of
            # input and fails, instead of holding the terminal until its time limit.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else updater_steps.child_stdout(),
            stderr=subprocess.PIPE if capture else None,
            start_new_session=os.name == "posix",
            env=env,
            # Without these, a console child of a parent that has no console (the
            # hourly heartbeat) opens a window on every git call of an update.
            **no_window_kwargs(),
        )
    except OSError as exc:
        raise UpdateError(f"cannot launch update command ({type(exc).__name__})") from exc
    group = proc.pid if os.name == "posix" else None
    # Success leaves grandchildren alone: killing the process group after a
    # successful communicate() risks SIGKILL on a reused PGID, and would take
    # down legitimately daemonized helpers. Only a still-running child (poll
    # is None: timeout, interrupt) is stopped via force_stop_process_tree.
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
            group = None
        except subprocess.TimeoutExpired as exc:
            stopped = force_stop_process_tree(proc, process_group=group)
            if stopped:
                group = None
            try:
                proc.communicate(timeout=1)
            except subprocess.TimeoutExpired:
                stopped = False
            suffix = "" if stopped else "; process cleanup not confirmed"
            raise StepTimeout(
                f"update command timeout after {timeout:g}s{suffix}; outcome may be unknown", waited=timeout,
            ) from exc
        result = subprocess.CompletedProcess(list(args), proc.returncode, out, err)
    except OSError as exc:
        raise UpdateError(f"update command I/O failed ({type(exc).__name__})") from exc
    except BaseException:  # interrupted updater must not leave its command running
        force_stop_process_tree(proc, process_group=group)
        raise
    finally:
        if proc.poll() is None:
            force_stop_process_tree(proc, process_group=group)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise UpdateError(f"{' '.join(args)}: {detail}")
    return result


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return _run(["git", "-C", str(repo), *args], cwd=repo, check=check)


def _git_root(candidate: Path, *, label: str) -> Path:
    candidate = candidate.expanduser().resolve()
    if not candidate.exists():
        raise UpdateError(f"{label} path does not exist: {candidate}")
    lookup = candidate if candidate.is_dir() else candidate.parent
    probe = _run(
        ["git", "-C", str(lookup), "rev-parse", "--show-toplevel"],
        cwd=lookup,
        check=False,
    )
    if probe.returncode != 0:
        raise UpdateError(f"{label} is not inside a Git repository: {candidate}")
    return Path(probe.stdout.strip()).resolve()


def resolve_repositories(environ: Mapping[str, str]) -> tuple[Path, Path]:
    engine_hint = environ.get("AGENT_ENGINE_ROOT")
    if engine_hint:
        engine_repo = _git_root(Path(engine_hint), label="AGENT_ENGINE_ROOT")
    else:
        engine_repo = _git_root(Path(__file__).resolve(), label="engine script")

    if not (engine_repo / "VERSION").is_file() or not (engine_repo / "03-INFRA").is_dir():
        raise UpdateError(f"not a complete NeXgen Engine clone: {engine_repo}")

    data_hint = environ.get("AGENT_VAULT_DATA") or environ.get("KNOWLEDGE_VAULT_PATH")
    if data_hint:
        data_repo = _git_root(Path(data_hint), label="vault data path")
    else:
        home_hint = environ.get("HOME") or environ.get("USERPROFILE")
        default_home = Path(home_hint).expanduser() if home_hint else resolve_home()
        default_data = default_home / "KnowledgeVault"
        if default_data.resolve() == engine_repo or (default_data / ".git").exists():
            data_repo = _git_root(default_data, label="default KnowledgeVault")
        else:
            data_repo = engine_repo
    return engine_repo, data_repo


def _current_version(engine_repo: Path) -> str:
    value = (engine_repo / "VERSION").read_text(encoding="utf-8").strip()
    update_channel.version_tuple(value)
    return value


def _changelog_between(engine_repo: Path, current: str, target: str) -> str:
    changelog = _git(engine_repo, "show", f"{target}:CHANGELOG.md").stdout
    current_v = update_channel.version_tuple(current)
    target_v = update_channel.version_tuple(target)
    matches = list(CHANGELOG_HEADING.finditer(changelog))
    sections: list[str] = []
    for index, match in enumerate(matches):
        version = update_channel.version_tuple(match.group(1))
        if current_v < version <= target_v:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(changelog)
            sections.append(changelog[match.start():end].strip())
    if not sections:
        raise UpdateError(f"CHANGELOG.md has no entry between v{current} and {target}")
    return "\n\n".join(sections)


def _assert_clean(repo: Path, *, label: str) -> None:
    status = _git(repo, "status", "--porcelain=v1", "--untracked-files=normal").stdout.strip()
    if status:
        sample = "\n".join(status.splitlines()[:8])
        raise UpdateError(
            f"{label} repository is dirty; commit or stash your work yourself before updating:\n{sample}"
        )


def _assert_attached_branch(engine_repo: Path) -> None:
    branch = _git(engine_repo, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if branch.returncode != 0 or not branch.stdout.strip():
        raise UpdateError("engine checkout is detached; attach it to its normal branch before updating")


def _is_ancestor(engine_repo: Path, target: str) -> bool:
    relation = _git(
        engine_repo,
        "merge-base",
        "--is-ancestor",
        "HEAD",
        target,
        check=False,
    )
    return relation.returncode == 0


def _assert_fast_forward(engine_repo: Path, target: str) -> None:
    if not _is_ancestor(engine_repo, target):
        raise UpdateError(
            f"{target} is not a fast-forward from the current engine branch; "
            "resolve local branch history manually"
        )


def _assert_merge_identity(engine_repo: Path) -> None:
    identity = _git(engine_repo, "var", "GIT_COMMITTER_IDENT", check=False)
    if identity.returncode != 0:
        raise UpdateError(
            "the single-clone update needs a Git user.name and user.email to "
            "preserve local data commits in a merge"
        )


def _commit_split_pin(
    *,
    pin_file: Path,
    target_head: str,
    target: str,
    data_repo: Path,
    entry: list[str],
) -> None:
    from nexgen_core.vault_readonly import readonly_reason

    if readonly_reason(data_repo):
        # The pin lives in the Vault, and this machine reads the Vault rather than
        # writing it: publishing from here is the one thing the role forbids. The
        # clone that owns the worktree publishes it; this machine still runs the
        # release it just installed.
        print("The engine pin is not published from this machine: it reads the Vault, and its notes are written with the vault-library.")
        return
    try:
        atomic_write_text(pin_file, f"{target_head}\n")
    except OSError as exc:
        raise UpdateError(f"cannot update engine pin {pin_file}: {exc}") from exc
    relative_pin = pin_file.relative_to(data_repo).as_posix()
    result = _run(
        [
            *entry,
            "vault",
            "push",
            "-m",
            f"Pin NeXgen Engine to {target}",
            "--",
            relative_pin,
        ],
        cwd=data_repo,
        check=False,
        capture=False,
    )
    if result.returncode != 0:
        raise UpdateError("nexgen vault push could not commit and publish the updated engine pin")
    try:
        published_pin = pin_file.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise UpdateError(f"cannot verify engine pin {pin_file}: {exc}") from exc
    if published_pin != target_head:
        raise UpdateError("engine pin does not match the installed release after nexgen vault push")
    _assert_clean(data_repo, label="data")


def _release_verdict(engine_repo: Path, target: str) -> TagVerdict:
    """Verifies the release tag against the anchor in the installed tree.

    A wrong or foreign signature is refused here, in every mode and for
    ``--check`` too: reporting "update available" for a release that no
    installed copy would accept is worse than saying so. What to do about a
    release that cannot be verified at all is the caller's policy.
    """
    verdict = verify_release_tag(engine_repo, target)
    if verdict.status in (BAD, UNTRUSTED):
        raise UpdateRefused(
            f"release {target} is not signed by a trusted release key: {verdict.detail}. "
            "Nothing was installed. If this is a legitimate release, the maintainer has to publish "
            "it with a key the installed copies pin (see SECURITY.md, 'Release signatures')"
        )
    return verdict


def _state_dir(env: Mapping[str, str]) -> Path:
    """The machine state directory of the environment the updater was given.

    Read from `env`, not from the process: the heartbeat (and the tests) hand
    the updater a mapping built for one install, and the lock and the
    rejected-release memory must live with that install, not with whatever the
    process happens to inherit.
    """
    explicit = env.get("AGENT_STATE_DIR")
    return resolve_state_dir(override=Path(explicit) if explicit else None)


def _read_rejected(state_dir: Path) -> dict[str, Any]:
    try:
        data = json.loads((state_dir / REJECTED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _record_rejected(state_dir: Path, target: str, reason: str) -> None:
    try:
        atomic_write_text(
            state_dir / REJECTED_FILE,
            json.dumps({"target": target, "reason": reason[:500], "at": time.time()}, indent=2) + "\n",
        )
    except OSError:
        pass  # remembering is a courtesy; failing to would only mean one retry


def _clear_rejected(state_dir: Path) -> None:
    try:
        (state_dir / REJECTED_FILE).unlink()
    except OSError:
        pass


def _read_ceiling(state_dir: Path) -> str:
    """The ceiling this machine's owner chose; anything unreadable is "patch"."""
    try:
        value = (state_dir / CEILING_FILE).read_text(encoding="utf-8").strip().lower()
    except OSError:
        return "patch"
    return value if value in CEILINGS else "patch"


def _assert_mergeable(engine_repo: Path, data_repo: Path, target: str, *, split_topology: bool) -> None:
    """The state the merge needs. Checked once early, for a clear refusal, and
    again under the host lock, because a guard cycle may have run in between."""
    _assert_attached_branch(engine_repo)
    _assert_clean(engine_repo, label="engine")
    if split_topology:
        _assert_clean(data_repo, label="data")
        _assert_fast_forward(engine_repo, target)
    elif not _is_ancestor(engine_repo, target):
        _assert_merge_identity(engine_repo)


def _lost_commits(engine_repo: Path, previous_head: str, *, target: str) -> list[str]:
    """The non-merge commits since `previous_head` that `target` does not carry.

    A listing git refuses raises instead of answering "nothing to lose": that empty
    answer is how a reset erased what a person had committed during the update, and
    what the moving channels got when they handed git their display label here.
    """
    listed = _git(engine_repo, "rev-list", "--no-merges", f"{previous_head}..HEAD", "--not", target, check=False)
    if listed.returncode:
        raise UpdateError(
            "git rev-list could not answer whether commits made on the engine would be lost "
            f"({(listed.stderr or listed.stdout).strip() or listed.returncode}); "
            "not resetting: safety cannot be proven"
        )
    return listed.stdout.split()


def _roll_back(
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
    print(f"nexgen update: ERROR: {exc}", file=sys.stderr)
    print(f"The {'unattended ' if unattended else ''}update to {target.label} failed; going back to {previous_label}.", file=sys.stderr)
    try:
        with host_mutation("nexgen-update-rollback", state_dir=state_dir, timeout=UPDATE_LOCK_WAIT_SECONDS):
            _git(exc.engine_repo, "merge", "--abort", check=False)
            foreign = _lost_commits(exc.engine_repo, exc.previous_head, target=target.ref)
            if foreign:
                raise UpdateError(f"{len(foreign)} commit(s) made on the engine during the update would be lost")
            _git(exc.engine_repo, "reset", "--hard", exc.previous_head)
    except (LockTimeoutError, UpdateError, OSError) as rollback_exc:
        print(
            f"nexgen update: the rollback itself failed "
            f"({rollback_exc if isinstance(rollback_exc, UpdateError) else type(rollback_exc).__name__}). "
            f"The engine is left as it is. By hand:\n  git -C {exc.engine_repo} reset --hard {exc.previous_head}",
            file=sys.stderr,
        )
        return EXIT_ROLLBACK_FAILED

    notes: list[str] = []
    if pin_file:
        try:
            _commit_split_pin(
                pin_file=pin_file, target_head=exc.previous_head, target=previous_label,
                data_repo=data_repo, entry=entry,
            )
        except UpdateError as pin_exc:
            notes.append(f"the engine pin was not restored: {pin_exc}")
    try:
        realigned = _run([*entry, "apply"], cwd=data_repo, check=False, capture=False)
    except (UpdateError, OSError) as apply_exc:
        notes.append(f"nexgen sync from the restored tree could not run ({type(apply_exc).__name__})")
    else:
        if realigned.returncode != 0:
            notes.append("nexgen sync from the restored tree also failed")
    if unattended:
        _record_rejected(state_dir, target.ref, str(exc))
    for note in notes:
        print(f"nexgen update: WARNING: {note}", file=sys.stderr)
    if unattended:
        print(
            f"Rolled back to {previous_label}. Unattended updates will skip {target.label}; "
            f"review it and run 'nexgen update --target {target.label.removeprefix('v')}' to try again.",
            file=sys.stderr,
        )
    elif cut_off:
        print(f"Rolled back to {previous_label}; the update starts again from there.", file=sys.stderr)
    else:
        print(f"Rolled back to {previous_label}. Fix the failure above, then run 'nexgen update' again.", file=sys.stderr)
    return EXIT_ROLLED_BACK


def _doctor(entry: list[str], *, data_repo: Path) -> tuple[int | None, int]:
    result = _run([*entry, "doctor", "--summary"], cwd=data_repo, check=False)
    if result.stdout:
        print(result.stdout.rstrip())
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    text = f"{result.stdout}\n{result.stderr}"
    counts = {name: re.search(rf"\b{name}=(\d+)\b", text) for name in ("FAIL", "OK", "WARN")}
    number = {name: int(found.group(1)) if found else None for name, found in counts.items()}
    return DoctorOutcome(number["FAIL"], result.returncode, number["OK"], number["WARN"])


def _assert_within_unattended_ceiling(current: str, target: str, ceiling: str = "patch") -> None:
    """Refuses an unattended jump larger than this machine's ceiling.

    The ceiling defaults to the smallest possible jump: same major, same
    minor. A minor or major release changes behaviour a human has not read
    about yet, so unattended mode declines it. A machine whose owner also
    writes the releases can raise it to "minor" (`--set-unattended-ceiling`);
    a major release is never taken unattended. The message names the
    recovery -- running the interactive command by hand -- not the check
    that failed, per the self-upgrader's contract.
    """
    current_major, current_minor, _ = update_channel.version_tuple(current)
    target_major, target_minor, _ = update_channel.version_tuple(target)
    allowed = target_major == current_major and (ceiling == "minor" or target_minor == current_minor)
    if not allowed:
        kind = "major" if target_major != current_major else "minor"
        raise UpdateError(
            f"unattended update refuses the jump from v{current} to {target} "
            f"({kind} version change, this machine's ceiling is {ceiling}); recover by running "
            f"'nexgen update --target {target.removeprefix('v')}' interactively "
            "to review the release notes and confirm it by hand"
        )


def _confirm(input_fn: Callable[[str], str], *, current: str, target: str) -> bool:
    try:
        answer = input_fn(f"Upgrade NeXgen Engine from v{current} to {target}? [y/N] ")
    except EOFError:
        raise ConfirmationNeeded(t(
            "A confirmation is needed and there is no keyboard to ask. "
            "Look at the plan with 'nexgen update --check', then run 'nexgen update --yes'."
        )) from None
    return answer.strip().lower() in {"y", "yes"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexgen-update",
        description=t("Check and deliberately install a released NeXgen Engine tag."),
    )
    parser.add_argument(
        "--check", "--dry-run", dest="check",
        action="store_true",
        help=t("check and show release notes without moving the installed branch"),
    )
    parser.add_argument("--yes", action="store_true", help=t("confirm the displayed update plan non-interactively"))
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help=t("install even when the release signature cannot be verified (explicit opt-in, never default)"),
    )
    parser.add_argument(
        "--unattended",
        action="store_true",
        help=t(
            "apply a released update without a confirmation prompt, but only a "
            "patch-level jump (same major.minor); refuses a minor or major "
            "release instead of asking"
        ),
    )
    parser.add_argument(
        "--json", action="store_true",
        help=t("print one JSON object on stdout (from, to, updated, steps, rolled_back, doctor, error); the text goes to stderr"),
    )
    parser.add_argument("--target", metavar="vX.Y.Z", help=t("install this released tag instead of the newest one"))
    parser.add_argument(
        "--channel",
        choices=update_channel.CHANNELS,
        default=None,
        help=t(
            "which NeXgen Engine this machine follows: stable (released tags, the default), "
            "nightly (the tip of developer, signed and green on the CI gates it "
            "requires) or beta (the newest signed commit the full nightly suite proved). "
            "The nightly and beta channels are closed on an installation whose private "
            "config does not open them. The choice is remembered; without the flag the remembered channel is used"
        ),
    )
    parser.add_argument(
        "--set-unattended-ceiling",
        choices=CEILINGS,
        help=t("remember on this machine how large a jump --unattended may take (a major one never), then exit"),
    )
    return parser


def _report_post_merge_error(exc: PostMergeError, pin_file: Path | None) -> int:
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


def _came_from_label(current: str, previous_head: str, *, release: bool) -> str:
    """Where a rollback goes back to: `vX.Y.Z` on stable, the short commit on a moving channel.

    `previous_label` (the parameter `_roll_back` takes) is this string: on nightly
    channel a version number would name a release the machine was not running.
    """
    if release:
        return f"v{current}"
    return previous_head[:9] or current


def _recover_failed_update(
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
    code = _roll_back(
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
        _report_post_merge_error(exc, pin_file)
        return EXIT_ROLLBACK_FAILED
    return 1


def _announce(engine_repo: Path, data_repo: Path, current: str, target: update_channel.TargetPlan) -> None:
    print(f"Engine: {engine_repo}")
    print(f"Data:   {data_repo}")
    print(f"Current: v{current}")
    print(f"Channel: {target.channel}")
    if target.channel_target is not None:
        print(f"Target:  {target.label} (VERSION {target.version}; {target.channel_target.detail})")
    else:
        print(f"Latest released target: {target.ref}")


def _settled(engine_repo: Path, current: str, target: update_channel.TargetPlan, *, requested: str | None) -> bool:
    """True when there is nothing to do, with the reason printed. Never moves the tree."""
    if not target.release:
        if target.rev == _git(engine_repo, "rev-parse", "HEAD").stdout.strip():
            print(f"NeXgen Engine is already at {target.label}.")
            return True
        return False
    if update_channel.version_tuple(target.version) < update_channel.version_tuple(current):
        # Two different situations, and only one of them is a fault. Somebody who
        # names an older version explicitly asked for a thing that will not
        # happen, and has to be told so. Being ahead of the newest release is
        # simply what running a pre-release looks like: reporting it hourly as a
        # refusal told a person that something had gone wrong when nothing had.
        if requested:
            raise UpdateError(
                f"refusing to downgrade from v{current} to {target.ref}; use the manual recovery runbook"
            )
        print(
            f"v{current} is ahead of the newest release ({target.ref}): nothing to update to. "
            f"Expected on a pre-release; the next published release will be picked up."
        )
        return True
    if update_channel.version_tuple(target.version) == update_channel.version_tuple(current):
        print("NeXgen Engine is already at the requested released version.")
        from nexgen_core.update_notes import say_if_tree_off_release

        say_if_tree_off_release(engine_repo, target.ref, _git)
        return True
    return False


def _present_notes(engine_repo: Path, current: str, target: update_channel.TargetPlan, report: Report) -> TagVerdict:
    """Shows what the target carries and returns the signature verdict that admits it."""
    if target.release:
        print("\nRelease notes:\n")
        notes = _changelog_between(engine_repo, current, target.ref)
        report.notes = updater_steps.headlines(notes)
        print(notes)
        verdict = _release_verdict(engine_repo, target.ref)
    else:
        print(f"\nCommits carried by {target.label}:\n")
        print(update_channel.commits_at(engine_repo, target.rev))
        # The signature was judged when the target was chosen, against the same
        # anchor a release uses. Judging it again here could only produce a
        # second answer to a question already answered.
        verdict = target.channel_target.verdict  # type: ignore[union-attr]
    if verdict.ok:
        print(f"\nRelease signature: verified ({verdict.detail}).")
    else:
        print(f"\nWARNING: the signature of {target.ref} could not be verified: {verdict.detail}.", file=sys.stderr)
    return verdict


def _remember_channel(state_dir: Path, channel: str) -> None:
    """Records the choice; a state file that cannot be written is a note, never a rollback."""
    try:
        update_channel.write_channel(state_dir, channel)
    except OSError as exc:  # nexgen: allow reason="a state file that cannot be written must not undo an update that already worked"
        print(f"nexgen update: WARNING: the channel choice was not recorded ({exc})", file=sys.stderr)


def _gate_on_signature(args: argparse.Namespace, target: update_channel.TargetPlan, verdict: TagVerdict) -> None:
    """The release policy on an unverified signature, or nothing when it is verified.

    Installing without a check happens in exactly two cases: the machine has no
    verifier program at all (BAD and UNTRUSTED already refused inside
    _release_verdict, in every mode), or the installer said so with
    --allow-unverified. An unsigned or otherwise unverifiable release without
    the flag refuses below: anyone able to publish an unsigned tag must not be
    able to install code on a whole fleet of unattended machines.
    """
    if verdict.ok:
        return
    if args.unattended and not verdict.no_verifier:
        raise UpdateError(
            f"unattended update refuses {target.ref}: its signature could not be verified "
            f"({verdict.detail}); recover by running 'nexgen update --target {target.ref.removeprefix('v')}' "
            "--allow-unverified interactively once you have checked the release"
        )
    if args.allow_unverified or verdict.no_verifier:
        print(f"\nNote: the signature of {target.ref} could not be checked on this machine; installing anyway.")
        return
    raise UpdateRefused(
        f"release {target.ref} could not be verified ({verdict.detail}). "
        "Nothing was installed. Rerun with --allow-unverified only after checking the release by hand."
    )


def _enforce_ceiling(args: argparse.Namespace, target: update_channel.TargetPlan, current: str, state_dir: Path) -> None:
    """The ceiling caps an unattended RELEASE jump; a nightly or beta target is a proved opt-in."""
    if args.unattended and target.release:
        _assert_within_unattended_ceiling(current, target.ref, _read_ceiling(state_dir))


def _stop_if_settled(
    engine_repo: Path, current: str, target: update_channel.TargetPlan, args: argparse.Namespace, state_dir: Path,
) -> bool:
    """True when there is nothing to install; remembers an explicit channel choice either way.

    A switch to a channel that is already installed is still an answer:
    `--channel stable` on a machine that follows nightly and is already at the release
    has to be remembered, or the next bare run would follow nightly again.
    """
    if not _settled(engine_repo, current, target, requested=args.target):
        return False
    if args.channel:
        _remember_channel(state_dir, target.channel)
    return True


def _rolled_back_before(state_dir: Path, target: str) -> bool:
    """True when an unattended update of this exact target already failed and was undone.

    `target` is the commit `_record_rejected` stores, not the moving channel's label.
    """
    if _read_rejected(state_dir).get("target") != target:
        return False
    print(
        f"{target} was rolled back after a failed unattended update; unattended updates skip it. "
        f"Review it, then run 'nexgen update --target {target.removeprefix('v')}' to try again."
    )
    return True


def _report_success(report: Report, target: update_channel.TargetPlan, post_fail: int | None) -> None:
    """The end of a good update, in five lines at most: where from and to, how long, what changed, the doctor."""
    if post_fail == 0:
        print(f"\nNeXgen Engine {target.label} installed: doctor reports no failures.")
    else:
        print(f"\nNeXgen Engine {target.label} installed with no new doctor failures ({post_fail} pre-existing).")
    seconds = round(time.monotonic() - report.started)
    print(t("From {origin} to {target} in {seconds}s.", origin=report.from_version, target=target.label, seconds=seconds))
    if report.rollback_command:
        print(t("To go back to the commit before this update: {command}", command=report.rollback_command))
    for note in report.notes:
        print(note)
    after, before = report.doctor.get("after"), report.doctor.get("before")
    if after and before:
        print(t(
            "Doctor: {fail} fail, {ok} ok, {warn} warn (before: {before_fail} fail).",
            fail=after["fail"], ok=after["ok"], warn=after["warn"], before_fail=before["fail"],
        ))


def _redeploy_stacks(
    *,
    engine_repo: Path,
    data_repo: Path,
    state_dir: Path,
    previous_head: str,
    target: update_channel.TargetPlan,
) -> list[str]:
    """Rebuilds the deployed stack this update moved, on the machine that runs it.

    It runs before the final doctor on purpose. The doctor measures the deployed
    commit, so a stack that did not rebuild is a failure of *this* update and is
    undone with it, engine and container together: a machine that serves new
    code from an engine it then rolled back would be the half-new machine the
    updater exists to prevent. The deploy has already put its own container back
    on the image that worked when it fails, so the rollback below starts from a
    consistent server.
    """
    from nexgen_core.deploy import after_update

    deployed = after_update.deploy_after_update(
        engine_repo=engine_repo, vault_data=data_repo, state_dir=state_dir,
        previous_head=previous_head or target.rev, target_rev=target.rev,
    )
    if deployed:
        print(f"\nRedeployed on this server: {', '.join(deployed)}.")
    return deployed


def _line_buffered() -> None:
    """Every line reaches a pipe as it is printed: a reader that relays this to a phone sees where the update is."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(line_buffering=True)


class DoctorOutcome(tuple):
    """`(fail, returncode)` as the doctor step has always returned it, plus the other two counts it printed."""

    def __new__(cls, fail: int | None, returncode: int, ok: int | None = None, warn: int | None = None):
        outcome = super().__new__(cls, (fail, returncode))
        outcome.ok, outcome.warn = ok, warn
        return outcome


def _doctor_counts(outcome: tuple) -> dict[str, int | None]:
    """The `fail`, `ok` and `warn` numbers of a doctor run, for the report."""
    return {"fail": outcome[0], "ok": getattr(outcome, "ok", None), "warn": getattr(outcome, "warn", None)}


def _readable(outcome: tuple, *, label: str) -> None:
    """A doctor summary the update can reason about, or the refusal that says why not."""
    fail, returncode = outcome
    if fail is None:
        raise UpdateError(f"{label} doctor did not return a readable FAIL summary")
    if returncode != 0 and fail == 0:
        raise UpdateError(f"{label} doctor returned an inconsistent result")


class _Mutation:
    """Where the engine was before the merge, and whether the merge has begun: what a rollback needs."""

    def __init__(self) -> None:
        self.previous_head = ""
        self.started = False
        self.journaled = False


def _file_in_use(merge: subprocess.CompletedProcess[str]) -> bool:
    """True when a failed merge says a program holds a file open: only Windows refuses to replace one."""
    if not REFUSES_OPEN_FILES:
        return False
    text = " ".join((merge.stderr, merge.stdout)).lower()
    return any(mark in text for mark in ("unable to unlink", "permission denied", "being used by another process"))


def _merge_waiting_for_files(engine_repo: Path, merge_mode: str, target: update_channel.TargetPlan, previous_head: str):
    """The merge, tried again a few times while a program holds one of the engine's files open.

    An agent CLI, an MCP server started from this tree or the antivirus lets go within seconds. Each failed try is
    put back first (`merge --abort`, then the tree it started clean from), so a retry never meets a half-new tree.
    """
    merge = _git(engine_repo, "merge", merge_mode, target.ref, check=False)
    for wait in MERGE_RETRY_SECONDS:
        if merge.returncode == 0 or not _file_in_use(merge):
            break
        _git(engine_repo, "merge", "--abort", check=False)
        _git(engine_repo, "reset", "--hard", previous_head, check=False)
        print(t("A program is holding a file of the engine open; trying again in {seconds}s...", seconds=f"{wait:g}"), flush=True)
        time.sleep(wait)
        merge = _git(engine_repo, "merge", merge_mode, target.ref, check=False)
    return merge


def _merge_step(
    *, args: argparse.Namespace, engine_repo: Path, data_repo: Path, state_dir: Path,
    target: update_channel.TargetPlan, split_topology: bool, merge_mode: str, mutation: _Mutation,
    current: str, pin_file: Path | None,
) -> str | None:
    """Takes the host lock and merges the target. Returns what the merge printed.

    None means the unattended update gave the lock up to another sync and changed nothing.
    """
    lock = host_mutation("nexgen-update", state_dir=state_dir, timeout=UPDATE_LOCK_WAIT_SECONDS)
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
        # Whatever the guard did while we waited for the lock or for an
        # answer at the prompt, the merge needs the state checked above.
        # The lock covers ONLY the merge: pin (vault-push) and apply run
        # as child processes that take the same host lock themselves.
        # Holding it across them would deadlock (lock is not re-entrant
        # across processes, see lock.host_mutation). A guard cycle racing
        # between merge and apply is resolved by re-running apply.
        _assert_mergeable(engine_repo, data_repo, target.ref, split_topology=split_topology)
        previous_head = _git(engine_repo, "rev-parse", "HEAD").stdout.strip()
        mutation.previous_head, mutation.started = previous_head, True
        # Written before the engine moves and removed when the machine is whole again: a run that finds it
        # knows the one before was cut off between two steps.
        updater_lock.write_journal(
            state_dir, previous_head=previous_head, previous_label=_came_from_label(current, previous_head, release=target.release),
            target_ref=target.ref, target_rev=target.rev, target_label=target.label, target_version=target.version,
            target_channel=target.channel, release=target.release, pin_file=str(pin_file) if pin_file else None, step="merge",
        )
        mutation.journaled = True
        merge = _merge_waiting_for_files(engine_repo, merge_mode, target, previous_head)
        if merge.returncode != 0:
            _git(engine_repo, "merge", "--abort", check=False)
            ref_moved = _git(engine_repo, "rev-parse", "HEAD").stdout.strip() != previous_head
            detail = (merge.stderr or merge.stdout or "merge failed").strip()
            if ref_moved:
                raise PostMergeError(
                    f"merge {merge_mode} {target.label} failed after the engine ref moved: {detail}",
                    previous_head=previous_head, engine_repo=engine_repo,
                )
            if _file_in_use(merge):
                # The engine ref did not move, but a checkout that failed half way has replaced some files:
                # the tree was clean when the merge began, so putting it back is exact.
                _git(engine_repo, "reset", "--hard", previous_head, check=False)
            _assert_clean(engine_repo, label="engine after failed merge")
            if _git(engine_repo, "rev-parse", "--quiet", "--verify", "MERGE_HEAD", check=False).returncode == 0:
                raise UpdateError("failed merge cleanup left an active merge")
            mutation.started = False
            hint = (
                t(" A program is holding a file of the engine open (an agent CLI, an MCP server, an antivirus): close it, then run the update again.")
                if _file_in_use(merge) else ""
            )
            raise UpdateError(
                f"merge {merge_mode} {target.label}: {detail}\n"
                f"The merge was rolled back; {engine_repo} is still at {previous_head[:9]}.{hint}"
            )
        return merge.stdout
    finally:
        lock.release()


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    input_fn: Callable[[str], str] = input,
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


def _repair_cut_off_update(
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
    code = _roll_back(
        exc, entry=entry, data_repo=data_repo, pin_file=pin, state_dir=state_dir, target=target,
        previous_label=previous, unattended=False, cut_off=True,
    )
    if code == EXIT_ROLLED_BACK:
        updater_lock.clear_journal(state_dir)
        return 0
    return code


def _update(args: argparse.Namespace, env: dict[str, str], input_fn: Callable[[str], str], report: Report) -> int:
    """One update run, step by step. `report` is filled as it goes, whatever the outcome."""
    mutation = _Mutation()
    engine_repo: Path | None = None
    pin_file: Path | None = None
    state_dir: Path | None = None
    holding = contextlib.ExitStack()
    try:
        engine_repo, data_repo = resolve_repositories(env)
        entry = _tree_entry(engine_repo)
        split_topology = data_repo != engine_repo
        state_dir = _state_dir(env)
        current = _current_version(engine_repo)
        report.from_version = f"v{current}"
        log = StepLog(
            report, total=1 if args.check else (7 if split_topology else 6), environ=env,
            on_start=lambda name: updater_lock.mark_step(state_dir, name),
        )
        if args.check and updater_lock.read_journal(state_dir):
            print(t("A previous update was cut off: 'nexgen update --yes' puts the machine back and updates it."))
        if not args.check:
            # One update at a time on this machine, the hourly beat's included.
            left_behind = holding.enter_context(updater_lock.exclusive(state_dir))
            cut = updater_lock.read_journal(state_dir)
            if cut:
                repaired = _repair_cut_off_update(cut, entry=entry, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir)
                if repaired:
                    return repaired
                current = _current_version(engine_repo)  # the repair moved the engine back: this is the version to leave
                report.from_version = f"v{current}"
            elif left_behind:
                print(t("The previous update (pid {pid}) ended without finishing; nothing was left half done.", pid=left_behind.get("pid", "?")))
        channel = update_channel.resolve_channel(args.channel, state_dir, vault_data=data_repo)
        # Before anything is fetched or judged: an automatic update onto a moving
        # branch has no business running while the machine is in use.
        if update_window.defer_if_busy(unattended=args.unattended, channel=channel, state_dir=state_dir):
            return 0
        with log.step("fetch", t("Reading the release list and its notes")):
            target = update_channel.plan_target(
                engine_repo, state_dir, channel=channel, requested=args.target, vault_data=data_repo,
            )
            report.to_version = target.label
            _announce(engine_repo, data_repo, current, target)
            if _stop_if_settled(engine_repo, current, target, args, state_dir):
                return 0
            report.available = True

            _enforce_ceiling(args, target, current, state_dir)
            if args.unattended and _rolled_back_before(state_dir, target.ref):
                return 0
            verdict = _present_notes(engine_repo, current, target, report)

        if args.check:
            print("\nCheck only. No installed files or branch were changed.")
            return 0

        _gate_on_signature(args, target, verdict)

        _assert_mergeable(engine_repo, data_repo, target.ref, split_topology=split_topology)

        pin_candidate = data_repo / "99-INDEX" / "ENGINE-PIN.txt"
        # In a split topology the pin is this machine's migration record:
        # create it when missing instead of silently leaving the fleet
        # unpinned (a "success" that diverges the next alignment).
        pin_file = pin_candidate if split_topology else None
        print("\nPlan:")
        merge_mode = "--ff-only" if split_topology else "--no-edit"
        print(f"  1. git merge {merge_mode} {target.label}")
        step = 2
        if pin_file:
            print(f"  {step}. update 99-INDEX/ENGINE-PIN.txt through nexgen vault push")
            step += 1
        print(f"  {step}. nexgen sync")
        step += 1
        print(f"  {step}. nexgen doctor --summary")

        if not (args.yes or args.unattended) and input_fn is input and not sys.stdin.isatty():
            raise ConfirmationNeeded(
                "no keyboard to ask for a yes: review the plan above, then run 'nexgen update --yes' to install it"
            )
        if not (args.yes or args.unattended) and not _confirm(input_fn, current=current, target=target.label):
            print("Update cancelled. No installed files or branch were changed.")
            return 0

        with log.step("doctor-before", t("Checking the machine before the update")):
            before = _doctor(entry, data_repo=data_repo)
            _readable(before, label="pre-upgrade")
            report.doctor["before"] = _doctor_counts(before)
        pre_fail = before[0]
        with log.step("merge", t("Installing {target}", target=target.label)):
            merged = _merge_step(
                args=args, engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir,
                target=target, split_topology=split_topology, merge_mode=merge_mode, mutation=mutation,
                current=current, pin_file=pin_file,
            )
        if merged is None:
            return 0
        previous_head = mutation.previous_head
        report.previous_commit = previous_head
        report.rollback_command = f"git -C {engine_repo} reset --hard {previous_head}"
        if merged:
            print(merged.rstrip())

        if pin_file:
            with log.step("pin", t("Publishing the engine pin")):
                try:
                    _commit_split_pin(
                        pin_file=pin_file,
                        target_head=target.rev,
                        target=target.label,
                        data_repo=data_repo,
                        entry=entry,
                    )
                except UpdateError as exc:
                    raise PostMergeError(
                        f"engine tag merged, but the private engine pin was not published: {exc}",
                        previous_head=previous_head,
                        engine_repo=engine_repo,
                    ) from exc

        with log.step("apply", t("Aligning this machine with {target} (nexgen sync)", target=target.label)):
            provision = _run([*entry, "apply"], cwd=data_repo, check=False, capture=False)
            if provision.returncode != 0:
                raise PostMergeError(
                    "engine tag merged, but nexgen sync failed",
                    previous_head=previous_head,
                    engine_repo=engine_repo,
                )

        # The server half of a Cloud-Server install moves with the engine: the
        # stack under 03-INFRA/deploy/ was built from the tree that just moved,
        # and the final doctor measures that gap. Undone with the update, whole.
        with log.step("deploy", t("Rebuilding the server stacks this release moved")):
            try:
                _redeploy_stacks(
                    engine_repo=engine_repo, data_repo=data_repo, state_dir=state_dir,
                    previous_head=previous_head, target=target,
                )
            except (OSError, subprocess.SubprocessError, NexgenError) as exc:
                raise PostMergeError(
                    f"engine tag merged, but a deployed stack did not rebuild: {exc}",
                    previous_head=previous_head,
                    engine_repo=engine_repo,
                ) from exc

        with log.step("doctor-after", t("Checking the machine after the update")):
            after = _doctor(entry, data_repo=data_repo)
            try:
                _readable(after, label="final")
            except UpdateError as exc:
                raise PostMergeError(
                    f"engine tag merged, but the {exc}", previous_head=previous_head, engine_repo=engine_repo,
                ) from exc
            report.doctor["after"] = _doctor_counts(after)
            post_fail = after[0]
            if pre_fail is not None and post_fail is not None and post_fail > pre_fail:
                raise PostMergeError(
                    f"final doctor introduced new failures: before={pre_fail}, after={post_fail}",
                    previous_head=previous_head,
                    engine_repo=engine_repo,
                )

        installed = _current_version(engine_repo)
        if installed != target.version:
            raise PostMergeError(
                f"VERSION is {installed}, expected {target.version}",
                previous_head=previous_head,
                engine_repo=engine_repo,
            )
        _clear_rejected(state_dir)
        _remember_channel(state_dir, target.channel)
        updater_lock.clear_journal(state_dir)
        report.updated = True
        _report_success(report, target, post_fail)
        return 0
    except update_channel.ChannelError as exc:
        # A channel that cannot answer, or that answered "nothing installable",
        # is a refusal this machine's owner can act on, not a crash. Only a
        # release this install cannot trust keeps exit 70, which the heartbeat
        # turns into an alert: a commit still waiting for its gates or its
        # signature comes back every hour and must stay quiet.
        print(f"nexgen update: ERROR: {exc}", file=sys.stderr)
        updater_steps.record_failure(report, exc, "fetch")
        loud = isinstance(exc, update_channel.ChannelRefused) and not isinstance(exc, update_channel.ChannelNotProved)
        return EXIT_REFUSED if loud else 1
    except (UpdateError, OSError, UnicodeError, subprocess.SubprocessError,
            KeyboardInterrupt) as exc:
        safe_error = exc if isinstance(exc, UpdateError) else UpdateError(f"update operation failed ({type(exc).__name__})")
        updater_steps.record_failure(report, safe_error, "preflight")
        if mutation.started and mutation.previous_head and engine_repo is not None:
            interrupted = exc if isinstance(exc, PostMergeError) else PostMergeError(
                f"update interrupted after the merge was started: {safe_error}",
                previous_head=mutation.previous_head, engine_repo=engine_repo,
            )
            code = _recover_failed_update(
                interrupted, args=args, entry=entry, data_repo=data_repo, pin_file=pin_file,
                state_dir=state_dir, target=target, report=report,
                previous_label=_came_from_label(current, mutation.previous_head, release=target.release),
            )
            if code != EXIT_ROLLBACK_FAILED:
                updater_lock.clear_journal(state_dir)
            return code
        if mutation.journaled:
            updater_lock.clear_journal(state_dir)  # the merge failed cleanly: nothing moved, nothing to repair
        if isinstance(exc, KeyboardInterrupt):
            print("nexgen update: interrupted before anything was changed.", file=sys.stderr)
            return 130
        print(f"nexgen update: ERROR: {safe_error}", file=sys.stderr)
        return exc.exit_code if isinstance(exc, (UpdateRefused, ConfirmationNeeded, LockBusy)) else 1
    except updater_lock.AlreadyRunning as busy:
        # The hourly beat meets a manual update (or the other way round): the second one steps aside at once.
        print(f"nexgen update: {busy}", file=sys.stderr)
        report.error = {"step": "lock", "message": str(busy), "remedy": t("Wait for the running update to finish, then run it again.")}
        return 0 if args.unattended else EXIT_BUSY_MANUAL
    finally:
        holding.close()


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
