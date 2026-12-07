"""Safe Git operations and remote management for NeXgen Engine v2.

Non-negotiable safety rules:
1. A working tree with unsaved user changes (dirty) is NEVER touched.
2. If there's a conflict or a rebase in progress, the operation stops immediately and states the abort command.
3. The authoritative push uses fetch + divergence check, with a clean rebase before publishing.
4. Configured mirrors are updated after the primary remote; a mirror failure never invalidates the primary.
"""
from __future__ import annotations

import logging
from pathlib import Path

from nexgen_core import secret_shapes
from nexgen_core.git_ops_remote import (  # noqa: F401 - re-exported: importers keep using git_ops
    ENGINE_UPSTREAMS,
    assert_safe_git_refs,
    engine_upstream_remotes,
    normalize_remote_url,
    resolve_remotes,
)
from nexgen_core.git_ops_run import run_git
from nexgen_core.git_ops_state import (  # noqa: F401 - re-exported: importers keep using git_ops
    INFRA_PATH_PREFIXES,
    GitState,
    GitStatusResult,
    auto_commit_infra_files,
    check_conflicts_or_rebase,
    get_current_branch,
    get_uncommitted_files,
    get_untracked_infra_files,
    inspect_git_state,
    is_infra_file,
    oldest_unpublished_commit_timestamp,
)
from nexgen_core.i18n import t

logger = logging.getLogger(__name__)


def list_quarantine_branches(repo_dir: Path) -> list[str]:
    """Lists all quarantine branches (e.g. quarantine/diverged-*)."""
    r = run_git(repo_dir, "branch", "--list", "quarantine/*", "--format=%(refname:short)")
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
    current = run_git(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD")
    if current.returncode != 0 or current.stdout.strip() != branch:
        return False, "", t("Refusing to quarantine: HEAD is on '{found}', not '{expected}'",
                            found=current.stdout.strip() or "detached HEAD", expected=branch)

    # Unsaved work first (Invariant 1): the hard reset below would flatten
    # the working tree. A status that cannot run is "I do not know", never
    # "clean", and one read decides -- a second read can fail and answer
    # "clean" over the dirty tree the first one saw.
    status = run_git(repo_dir, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if status.returncode != 0:
        return False, "", t("Cannot quarantine: git status unreadable ({error})", error=status.stderr.strip())
    if status.stdout.strip():
        return False, "", t("Cannot quarantine while there are uncommitted changes")

    # 1. Create quarantine branch at current HEAD
    b_res = run_git(repo_dir, "branch", q_branch)
    if b_res.returncode != 0:
        return False, "", t("Failed to create quarantine branch {branch}: {error}", branch=q_branch, error=b_res.stderr.strip())

    # 2. Hard reset local branch to remote/branch
    r_res = run_git(repo_dir, "reset", "--hard", f"{remote}/{branch}")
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


def fast_forward_merge(repo_dir: Path, remote: str = "origin", branch: str = "main") -> tuple[bool, str]:
    """Performs a safe fast-forward merge (--ff-only) when the state is BEHIND."""
    try:
        assert_safe_git_refs(remote, branch)
    except ValueError as exc:
        return False, t("Refusing unsafe git ref: {error}", error=exc)
    res = run_git(repo_dir, "merge", "--ff-only", f"{remote}/{branch}")
    if res.returncode == 0:
        return True, t("Data updated successfully via fast-forward from {ref}", ref=f"{remote}/{branch}")
    return False, t("Fast-forward failed: {error}", error=res.stderr.strip())


def _publish_changes_impl(
    repo_dir: Path,
    branch: str = "main",
    remote: str = "origin",
    mirrors: list[str] | None = None,
    commit_msg: str | None = None,
    files_to_commit: list[str] | None = None
) -> tuple[bool, str]:
    """Commits the work and publishes it to the authoritative remote and the mirrors.

    The local commit always happens, even in Local-Only mode: there's no
    remote to push to there, but the work still needs to be made safe in
    history. Skipping the commit too would mean reporting "done" to someone
    whose work no longer exists anywhere.
    """
    committed = False
    published = False

    # First, auto-commit any pending tracked infra files if no explicit files are provided
    if not files_to_commit and not commit_msg:
        auto_commit_infra_files(repo_dir)

    # The commit happens first, before any consideration of the remote.
    if commit_msg:
        if files_to_commit:
            add_res = run_git(repo_dir, "add", "--", *files_to_commit)
            if add_res.returncode != 0:
                return False, t("git add failed: {error}", error=add_res.stderr)

        # Check whether there's anything staged to commit
        paths = ["--", *files_to_commit] if files_to_commit else []
        staged_check = run_git(repo_dir, "diff", "--cached", "--quiet", *paths)
        if staged_check.returncode not in (0, 1):
            return False, t("Could not inspect staged changes: {error}", error=staged_check.stderr)
        if staged_check.returncode == 1:
            commit_args = ["--only", *paths] if files_to_commit else []
            c_res = run_git(repo_dir, "commit", "-m", commit_msg, *commit_args)
            if c_res.returncode != 0:
                return False, t("git commit failed: {error}", error=c_res.stderr)
            committed = True

    if remote in ("local", "none"):
        if committed:
            return True, t("Local commit done (Local-Only mode: no remote to update)")
        return True, t("Nothing to commit (Local-Only mode: no remote to update)")

    # The vault is private and the engine's repository is public: no push, whatever the remotes
    # file or the environment says. The commit above is already safe locally.
    leaks = engine_upstream_remotes(repo_dir, [remote, *(mirrors or [])])
    if leaks:
        return False, t(
            "Refusing to publish: {remote} is the engine's public repository ({url}), and the vault is private. "
            "The commit stays local; point the remote at your own private repository.",
            remote=leaks[0][0], url=secret_shapes.redact_url(leaks[0][1]),
        )

    # Fetch and verify before pushing
    fetch_res = run_git(repo_dir, "fetch", "--prune", remote, branch)
    if fetch_res.returncode != 0:
        if committed:
            return False, t(
                "{remote} unreachable: the commit stays local, publish it later with 'vault-push'",
                remote=remote,
            )
        return False, t("Could not reach {remote} for publishing", remote=remote)

    lh_r = run_git(repo_dir, "rev-parse", branch)
    rh_r = run_git(repo_dir, "rev-parse", f"{remote}/{branch}")
    mb_r = run_git(repo_dir, "merge-base", branch, f"{remote}/{branch}")
    if lh_r.returncode != 0 or rh_r.returncode != 0 or mb_r.returncode != 0:
        # No unchecked string comparisons: an empty ref would fall through
        # to the divergence branch and rebase onto a ref that does not
        # exist (first push, deleted remote, shallow clone).
        if committed:
            return False, t(
                "{remote} unreachable or without branch {branch}: the commit stays local, publish it later with 'vault-push'",
                remote=remote, branch=branch,
            )
        return False, t("Could not resolve {remote}/{branch} for publishing", remote=remote, branch=branch)
    lh, rh, mb = lh_r.stdout.strip(), rh_r.stdout.strip(), mb_r.stdout.strip()

    if lh != rh:
        if mb == rh:
            # We're ahead: normal push
            p_res = run_git(repo_dir, "push", remote, branch)
            if p_res.returncode != 0:
                return False, t("Push to {remote} failed: {error}", remote=remote, error=p_res.stderr)
            published = True
        elif mb == lh:
            # We're behind: fast-forward
            ff_ok, ff_msg = fast_forward_merge(repo_dir, remote=remote, branch=branch)
            if not ff_ok:
                return False, ff_msg
            published = True
        else:
            if files_to_commit:
                # An explicit-file caller did not authorize committing,
                # stashing, rebasing or quarantining another writer's work.
                return False, t(
                    "{remote}/{branch} moved during publication. The selected commit stays local; "
                    "resolve the divergence before retrying. Other staged work is unchanged.",
                    remote=remote, branch=branch,
                )
            # Divergence. Auto-commit any remaining infra files before rebase attempt
            auto_commit_infra_files(repo_dir)
            dirty = get_uncommitted_files(repo_dir)
            stashed = False
            if dirty:
                stash_before = run_git(repo_dir, "stash", "list", "--format=%H").stdout
                stash_res = run_git(repo_dir, "stash", "push", "-m", "nexgen-sync-auto-stash")
                # A stash entry either appeared or it did not: message
                # sniffing ("No local changes...") breaks across locales
                # and git versions, and a wrong True pops someone else's stash.
                stash_after = run_git(repo_dir, "stash", "list", "--format=%H").stdout
                stashed = stash_res.returncode == 0 and stash_after.strip() != stash_before.strip()

            rebase_res = run_git(repo_dir, "rebase", f"{remote}/{branch}")
            if rebase_res.returncode == 0:
                if stashed:
                    pop_res = run_git(repo_dir, "stash", "pop")
                    if pop_res.returncode != 0:
                        return False, t(
                            "Rebase succeeded but restoring the stashed changes failed: resolve the conflict, then push with 'vault-push'. "
                            "Nothing was pushed; the work is in 'git stash list'."
                        )
                p_res = run_git(repo_dir, "push", remote, branch)
                if p_res.returncode != 0:
                    return False, t("Push after rebase failed: {error}", error=p_res.stderr)
                published = True
            else:
                abort_res = run_git(repo_dir, "rebase", "--abort")
                if abort_res.returncode != 0:
                    if stashed:
                        run_git(repo_dir, "stash", "pop")
                    return False, t(
                        "Rebase failed and could not be aborted cleanly: resolve the state by hand "
                        "('git rebase --abort', 'git stash list'), then retry. Nothing was pushed."
                    )
                if stashed:
                    pop_res = run_git(repo_dir, "stash", "pop")
                    if pop_res.returncode != 0:
                        return False, t(
                            "Rebase aborted and stashed changes could not be restored: resolve the conflict, "
                            "then push with 'vault-push'. Nothing was pushed; the work is in 'git stash list'."
                        )
                # Isolate diverged commits to quarantine
                q_ok, _q_branch, q_msg = quarantine_diverged_commits(repo_dir, remote=remote, branch=branch)
                if q_ok:
                    # The work is safe, but it is no longer on the branch and it
                    # was not published. Reporting success here told a caller
                    # (an agent closing a session, a script checking the exit
                    # code) that a note had reached the remote when it had not.
                    return False, t(
                        "Not published: {detail} Reconcile the quarantine branch "
                        "('nexgen vault quarantine --diff <branch>'), then publish again.",
                        detail=q_msg,
                    )
                return False, t("Data has diverged from {remote}: {reason}", remote=remote, reason=q_msg)

    # Mirror update (best effort, but reported: a silent mirror failure
    # means the backup drifts for weeks until someone diffs it by hand).
    mirror_notes: list[str] = []
    if mirrors:
        seen: set[str] = set()
        for mirror in mirrors:
            if mirror in seen or mirror == remote:
                continue
            seen.add(mirror)
            m_res = run_git(repo_dir, "push", mirror, branch)
            if m_res.returncode != 0:
                # A plain push failed: the mirror may just be behind (safe
                # to overwrite) or diverged with commits pushed directly to
                # it (backup-only work that a force push would destroy).
                # Fetch first (ref update only, never touches work), then
                # count mirror-only commits before deciding.
                run_git(repo_dir, "fetch", "--prune", mirror, branch)
                uniq = run_git(repo_dir, "rev-list", "--count", f"{branch}..{mirror}/{branch}")
                try:
                    mirror_only = int((uniq.stdout or "").strip())
                except ValueError:
                    mirror_only = -1
                if mirror_only > 0:
                    mirror_notes.append(t(
                        "mirror {mirror} diverged with {count} unique commit(s); NOT overwritten "
                        "(primary is safe) -- merge them by hand, then retry",
                        mirror=mirror, count=mirror_only,
                    ))
                    continue
                if mirror_only < 0:
                    mirror_notes.append(t(
                        "mirror {mirror} not updated (could not inspect divergence); primary is safe, retry later",
                        mirror=mirror,
                    ))
                    continue
                m_res = run_git(repo_dir, "push", "--force-with-lease", mirror, branch)
            if m_res.returncode != 0:
                detail = (m_res.stderr or "").strip().splitlines()
                mirror_notes.append(t(
                    "mirror {mirror} not updated ({error}); primary is safe, retry the mirror later",
                    mirror=mirror, error=detail[-1] if detail else f"exit {m_res.returncode}",
                ))

    if committed or published:
        base = t("Published successfully")
        if mirror_notes:
            return True, base + ": " + "; ".join(mirror_notes)
        return True, base
    if mirror_notes:
        return True, "; ".join(mirror_notes)
    return True, t("Nothing to publish")


def publish_changes(
    repo_dir: Path,
    branch: str = "main",
    remote: str = "origin",
    mirrors: list[str] | None = None,
    commit_msg: str | None = None,
    files_to_commit: list[str] | None = None
) -> tuple[bool, str]:
    """Public wrapper: delegates to the private publish helper."""
    return _publish_changes_impl(
        repo_dir,
        branch=branch,
        remote=remote,
        mirrors=mirrors,
        commit_msg=commit_msg,
        files_to_commit=files_to_commit,
    )
