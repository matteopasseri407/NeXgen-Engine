"""Quarantine of diverged local commits.

One job: when the local branch has diverged from the remote and cannot be rebased,
park the local-only commits on a `quarantine/diverged-*` branch and reset the local
branch to the remote, so no work is lost and the checkout can follow the remote again.
It refuses while tracked files have unsaved changes, because the hard reset would
flatten them. `list_quarantine_branches` lists what was parked.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import git_ops_run
from nexgen_core.git_ops_remote import assert_safe_git_refs
from nexgen_core.i18n import t


def list_quarantine_branches(repo_dir: Path) -> list[str]:
    """Lists all quarantine branches (e.g. quarantine/diverged-*)."""
    r = git_ops_run.run_git(repo_dir, "branch", "--list", "quarantine/*", "--format=%(refname:short)")
    if r.returncode != 0 or not r.stdout.strip():
        return []
    return [b.strip() for b in r.stdout.splitlines() if b.strip()]


def _quarantine_diverged_commits_impl(
    repo_dir: Path, remote: str = "origin", branch: str = "main"
) -> tuple[bool, str, str]:
    """Isolates diverged local commits into a quarantine branch and resets local branch to remote.

    Refuses while tracked files have uncommitted changes: the hard reset
    would flatten the working tree (Invariant 1). Returns: (success,
    quarantine_branch_name, message).
    """
    try:
        assert_safe_git_refs(remote, branch)
    except ValueError as exc:
        return False, "", t("Refusing unsafe git ref: {error}", error=exc)
    import secrets
    import time
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    # Second-resolution stamps collide on rapid retry: the random suffix
    # makes the branch creation fail-closed instead of reusing a branch
    # that already holds someone else's quarantine.
    q_branch = f"quarantine/diverged-{timestamp}-{secrets.token_hex(3)}"

    # The quarantine only makes sense on the branch we were asked to
    # realign: resetting any other branch would move work nobody named.
    current = git_ops_run.run_git(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD")
    if current.returncode != 0 or current.stdout.strip() != branch:
        return False, "", t("Refusing to quarantine: HEAD is on '{found}', not '{expected}'",
                            found=current.stdout.strip() or "detached HEAD", expected=branch)

    # Unsaved work first (Invariant 1): the hard reset below would flatten
    # the working tree. A status that cannot run is "I do not know", never
    # "clean", and one read decides -- a second read can fail and answer
    # "clean" over the dirty tree the first one saw.
    status = git_ops_run.run_git(repo_dir, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if status.returncode != 0:
        return False, "", t("Cannot quarantine: git status unreadable ({error})", error=status.stderr.strip())
    if status.stdout.strip():
        return False, "", t("Cannot quarantine while there are uncommitted changes")

    # 1. Create quarantine branch at current HEAD
    b_res = git_ops_run.run_git(repo_dir, "branch", q_branch)
    if b_res.returncode != 0:
        return False, "", t("Failed to create quarantine branch {branch}: {error}", branch=q_branch, error=b_res.stderr.strip())

    # 2. Hard reset local branch to remote/branch
    r_res = git_ops_run.run_git(repo_dir, "reset", "--hard", f"{remote}/{branch}")
    if r_res.returncode != 0:
        return False, q_branch, t("Created {q_branch}, but reset to {remote}/{branch} failed: {error}",
                                  q_branch=q_branch, remote=remote, branch=branch, error=r_res.stderr.strip())

    return True, q_branch, t(
        "Diverged local commits moved to quarantine branch '{q_branch}'. Local branch reset to {remote}/{branch}.",
        q_branch=q_branch, remote=remote, branch=branch,
    )


def quarantine_diverged_commits(
    repo_dir: Path, remote: str = "origin", branch: str = "main"
) -> tuple[bool, str, str]:
    """Public wrapper: delegates to the private quarantine helper."""
    return _quarantine_diverged_commits_impl(repo_dir, remote=remote, branch=branch)
