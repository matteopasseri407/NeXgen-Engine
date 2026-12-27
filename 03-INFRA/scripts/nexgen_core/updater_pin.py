"""The Vault's half of a split update: align it first, publish the engine pin, leave nothing behind on a refusal.

One job: the one file an update writes in the person's Vault. The clone is fast-forwarded before the engine moves and
again before the pin is written; `vault push` rebases that one commit and tries again when another computer pushed in
between. A pin the remote still refuses is taken back, commit and file, and the refusal carries git's own reason.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core import git_ops, git_ops_run, updater_exec, updater_record, updater_tree
from nexgen_core.deploy.alignment import PIN_PATH
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.updater_errors import UpdateError

#: How the pin commit is titled; with the one file it touches, what says a commit is the updater's own.
PIN_SUBJECT = "Pin NeXgen Engine to "


class PinNotPublished(UpdateError):
    """The remote does not have the pin and this clone no longer does either: there is nothing to restore."""


def _remote_and_branch(data_repo: Path) -> tuple[str, str] | None:
    """Where the Vault is published, read as the publisher reads it. None: there is no remote to follow."""
    remote, _mirrors = git_ops.resolve_remotes(data_repo)
    branch = os.environ.get("KNOWLEDGE_VAULT_BRANCH") or git_ops.get_current_branch(data_repo)
    if remote in ("local", "none") or not branch:
        return None
    try:
        git_ops.assert_safe_git_refs(remote, branch)
    except ValueError:  # nexgen: allow reason="an unsafe ref is the publisher's refusal, said when the pin is pushed"
        return None
    if git_ops_run.run_git(data_repo, "remote", "get-url", remote).returncode:
        return None
    return remote, branch


def _is_pin_commit(data_repo: Path, commit: str) -> bool:
    shown = git_ops_run.run_git(data_repo, "log", "-1", "--format=%P%n%s", commit).stdout.splitlines()
    if len(shown) < 2 or len(shown[0].split()) != 1 or not shown[1].startswith(PIN_SUBJECT):
        return False
    touched = git_ops_run.run_git(data_repo, "diff-tree", "--no-commit-id", "--name-only", "-r", commit)
    return touched.stdout.split() == [PIN_PATH.as_posix()]


def drop_unpublished_pins(data_repo: Path) -> bool:
    """Takes back pin commits the remote never got. True when it did.

    Only when every commit the remote lacks is one: a commit of the person is never touched, and `reset --keep`
    refuses to overwrite anything edited. The remote's own pin stays what the fleet reads.
    """
    where = _remote_and_branch(data_repo)
    if where is None:
        return False
    upstream = f"{where[0]}/{where[1]}"
    ahead = git_ops_run.run_git(data_repo, "rev-list", f"{upstream}..HEAD").stdout.split()
    if not ahead or not all(_is_pin_commit(data_repo, commit) for commit in ahead):
        return False
    base = git_ops_run.run_git(data_repo, "merge-base", "HEAD", upstream).stdout.strip()
    return bool(base) and git_ops_run.run_git(data_repo, "reset", "--keep", base).returncode == 0


def _fast_forward(data_repo: Path) -> str | None:
    """Brings the clone up to its remote when that is a plain fast-forward. Returns what stands in the way."""
    where = _remote_and_branch(data_repo)
    if where is None:
        return None
    remote, branch = where
    fetched = git_ops_run.run_git(data_repo, "fetch", "--prune", remote, branch, timeout=120)
    if fetched.returncode:
        return t("the Vault cannot reach {remote}: {error}", remote=remote, error=fetched.stderr.strip())
    counted = git_ops_run.run_git(data_repo, "rev-list", "--left-right", "--count", f"HEAD...{remote}/{branch}")
    if counted.returncode:
        return t("the Vault cannot be compared with {remote}: {error}", remote=remote, error=counted.stderr.strip())
    ahead, behind = (int(part) for part in counted.stdout.split())
    if not behind:
        return None
    if ahead and drop_unpublished_pins(data_repo):
        ahead = 0
    if ahead:
        return t(
            "the Vault has {ahead} commit(s) of its own and {remote} has {behind} it lacks: run 'nexgen vault push' first",
            ahead=ahead, remote=remote, behind=behind,
        )
    both = updater_tree.in_the_way(git_ops_run.run_git, data_repo, f"{remote}/{branch}")
    if both:
        return t(
            "{files} changed here, not saved yet, and on another computer too. Move your copy out of {folder}, to the Desktop for example",
            files=", ".join(both), folder=data_repo,
        )
    merged, said = git_ops.fast_forward_merge(data_repo, remote=remote, branch=branch)
    return None if merged else said


def align_vault(data_repo: Path) -> None:
    """Before the engine moves: a Vault that cannot take the pin stops the update here, with nothing to undo."""
    from nexgen_core.vault_readonly import readonly_reason

    if readonly_reason(data_repo):
        return
    problem = _fast_forward(data_repo)
    if problem:
        raise UpdateError(t("Nothing was installed: {problem}. Then run 'nexgen update' again.", problem=problem))


def _take_back(data_repo: Path, pin_file: Path, before: str) -> bool:
    """Removes the pin commit the remote refused and puts the file back as `before` had it.

    What git had, not what the disk had: after a run killed in this step the disk holds that run's leftover.
    False: it is not safe to, so it stays.
    """
    relative = pin_file.relative_to(data_repo).as_posix()
    if not before:
        return False
    where = _remote_and_branch(data_repo)
    # A push that was tried again rebased the pin on what arrived: those commits are the remote's, not ours.
    if where is not None:
        base = git_ops_run.run_git(data_repo, "merge-base", "HEAD", f"{where[0]}/{where[1]}").stdout.strip()
        if base and git_ops_run.run_git(data_repo, "merge-base", "--is-ancestor", before, base).returncode == 0:
            before = base
    added = git_ops_run.run_git(data_repo, "rev-list", f"{before}..HEAD").stdout.split()
    if added:
        touched = git_ops_run.run_git(data_repo, "diff", "--name-only", before, "HEAD").stdout.split()
        published = where is not None and git_ops_run.run_git(
            data_repo, "merge-base", "--is-ancestor", "HEAD", f"{where[0]}/{where[1]}",
        ).returncode == 0
        # Only our own commit, only our file, and only while the remote does not have it.
        if published or len(added) != 1 or touched != [relative]:
            return False
        if git_ops_run.run_git(data_repo, "reset", "--soft", before).returncode:
            return False
    if git_ops_run.run_git(data_repo, "cat-file", "-e", f"{before}:{relative}").returncode == 0:
        return git_ops_run.run_git(data_repo, "checkout", "-q", before, "--", relative).returncode == 0
    git_ops_run.run_git(data_repo, "rm", "-q", "--cached", "--ignore-unmatch", "--", relative)
    try:
        pin_file.unlink(missing_ok=True)
    except OSError:  # nexgen: allow reason="False is the answer: the caller reports the push refusal and keeps the file"
        return False
    return True


def commit_split_pin(
    u,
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
        print(t("The engine pin is not published from this machine: it reads the Vault, and its notes are "
                "written with the vault-library."))
        return
    _fast_forward(data_repo)  # other computers write while an update runs; what stands in the way, the push reports
    head = git_ops_run.run_git(data_repo, "rev-parse", "HEAD")
    before = head.stdout.strip() if head.returncode == 0 else ""
    try:
        atomic_write_text(pin_file, f"{target_head}\n", newline="\n")  # the same bytes from every computer
    except OSError as exc:
        raise UpdateError(f"cannot update engine pin {pin_file}: {exc}") from exc
    _push_pin(u, pin_file, target, data_repo, entry, before)
    try:
        published_pin = pin_file.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise UpdateError(f"cannot verify engine pin {pin_file}: {exc}") from exc
    if published_pin != target_head:
        raise UpdateError("engine pin does not match the installed release after nexgen vault push")
    if git_ops_run.run_git(data_repo, "status", "--porcelain=v1", "--", pin_file.relative_to(data_repo).as_posix()).stdout.strip():
        raise UpdateError("the engine pin was written but nexgen vault push did not save it")


def _push_pin(u, pin_file: Path, target: str, data_repo: Path, entry: list[str], before: str) -> None:
    relative_pin = pin_file.relative_to(data_repo).as_posix()
    result = updater_exec.run_when_free(
        u, [*entry, "vault", "push", "-m", f"{PIN_SUBJECT}{target}", "--", relative_pin], cwd=data_repo, capture=True,
    )
    said = "\n".join(
        part.strip() for part in (getattr(result, "stdout", ""), getattr(result, "stderr", "")) if part and part.strip()
    )
    if result.returncode == 0:
        if said:
            print(said)
        return
    reason = f"nexgen vault push could not commit and publish the updated engine pin: {said or f'exit {result.returncode}'}"
    refusal = (PinNotPublished if _take_back(data_repo, pin_file, before) else UpdateError)(reason)
    refusal.cause = updater_record.cause_of(said)
    raise refusal
