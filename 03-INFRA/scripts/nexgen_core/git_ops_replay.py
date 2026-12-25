"""Realigns a publication of named files with a remote that moved: replay aside, then move the branch.

One job: put the selected commit on top of what arrived without touching anyone else's pending work.
The replay happens in a throwaway checkout, so a conflict leaves the Vault exactly as it was, and the
branch moves with git's two-way read-tree, which keeps what is staged or edited and refuses to
overwrite it. A commit whose change already arrived is dropped, not reported as a conflict, and the engine
pin is the last writer's: every computer publishes it, and an update must not go back because another got there first.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from nexgen_core import git_ops_run
from nexgen_core.deploy.alignment import PIN_PATH
from nexgen_core.i18n import t


def selected_only(repo_dir: Path, files: list[str], committed: bool, remote_head: str) -> bool:
    """Whether every commit not on the remote is the selected one: just made, or touching only the named files."""
    span = f"{remote_head}..HEAD"
    ahead = git_ops_run.run_git(repo_dir, "rev-list", "--count", span)
    merges = git_ops_run.run_git(repo_dir, "rev-list", "--count", "--merges", span)
    if ahead.returncode != 0 or merges.stdout.strip() != "0" or ahead.stdout.strip() == "0":
        return False
    if committed and ahead.stdout.strip() == "1":
        return True
    others = git_ops_run.run_git(repo_dir, "log", "--format=", "--name-only", span, "--", ".",
                                 *(f":(exclude){name}" for name in files))
    return others.returncode == 0 and not others.stdout.strip()


def _names(repo_dir: Path, *args: str) -> list[str]:
    """The paths one git command prints, one per line."""
    return [line for line in git_ops_run.run_git(repo_dir, *args).stdout.split("\n") if line]


def _conflict(files: list[str], detail: str, remote: str, branch: str) -> str:
    """The stop message of a real conflict, naming the files."""
    return t(
        "Conflict: {files} changed both here and on {remote}/{branch}. Nothing was pushed; "
        "the commit stays local.",
        files=", ".join(files) or detail, remote=remote, branch=branch,
    )


def _pick(side: Path, commit: str, prefer: tuple[str, ...]) -> str | None:
    """One commit on top of the side checkout. None when it is there, or when the remote already had its change."""
    picked = git_ops_run.run_git(side, *git_ops_run.stand_in_identity(side), "cherry-pick", "--allow-empty", *prefer, commit, timeout=120)
    if picked.returncode == 0:
        return None
    redundant = (
        git_ops_run.run_git(side, "rev-parse", "--quiet", "--verify", "CHERRY_PICK_HEAD").returncode == 0
        and git_ops_run.run_git(side, "diff", "--cached", "--quiet").returncode == 0
        and not _names(side, "diff", "--name-only", "--diff-filter=U")
    )
    if redundant and git_ops_run.run_git(side, "cherry-pick", "--skip", timeout=120).returncode == 0:
        return None
    return picked.stderr.strip()


def _replayed_head(repo_dir: Path, remote: str, branch: str, prefer: tuple[str, ...]) -> tuple[str, str | None]:
    """The local commits applied on the remote's head in a throwaway checkout: (new commit, error)."""
    with tempfile.TemporaryDirectory(prefix="nexgen-replay-") as holder:
        side = Path(holder) / "tree"
        added = git_ops_run.run_git(repo_dir, "worktree", "add", "--quiet", "--detach", str(side),
                                    f"{remote}/{branch}", timeout=120)
        if added.returncode != 0:
            return "", t("Rebase failed: {error}", error=added.stderr.strip())
        try:
            for commit in _names(repo_dir, "rev-list", "--reverse", f"{remote}/{branch}..{branch}"):
                refused = _pick(side, commit, prefer)
                if refused is not None:
                    return "", _conflict(_names(side, "diff", "--name-only", "--diff-filter=U"), refused, remote, branch)
            return git_ops_run.run_git(side, "rev-parse", "HEAD").stdout.strip(), None
        finally:
            git_ops_run.run_git(repo_dir, "worktree", "remove", "--force", str(side), timeout=120)


def replay_and_push(repo_dir: Path, remote: str, branch: str, files: list[str]) -> str | None:
    """Replay the selected commit on top of what arrived and push it. None when it was sent."""
    old = git_ops_run.run_git(repo_dir, "rev-parse", "HEAD").stdout.strip()
    # "theirs" is, for a cherry-pick, the commit being replayed: this computer's pin.
    pin_only = [name.replace("\\", "/") for name in files] == [PIN_PATH.as_posix()]
    new, error = _replayed_head(repo_dir, remote, branch, ("-X", "theirs") if pin_only else ())
    if error is not None:
        return error
    git_ops_run.run_git(repo_dir, "update-index", "-q", "--refresh")
    moved = git_ops_run.run_git(repo_dir, "read-tree", "-m", "-u", old, new, timeout=120)
    if moved.returncode != 0:
        pending = set(_names(repo_dir, "diff", "--name-only", "HEAD"))
        pending |= set(_names(repo_dir, "ls-files", "--others", "--exclude-standard"))
        clashing = sorted(pending & set(_names(repo_dir, "diff", "--name-only", old, new)))
        return _conflict(clashing, moved.stderr.strip(), remote, branch)
    ref = git_ops_run.run_git(repo_dir, "update-ref", "-m", "nexgen: replay on the remote", "HEAD", new, old)
    if ref.returncode != 0:
        git_ops_run.run_git(repo_dir, "read-tree", "-m", "-u", new, old, timeout=120)
        return t("Rebase failed: {error}", error=ref.stderr.strip())
    pushed = git_ops_run.run_git(repo_dir, "push", remote, branch)
    if pushed.returncode != 0:
        return t("Push after rebase failed: {error}", error=pushed.stderr)
    return None
