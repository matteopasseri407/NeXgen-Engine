"""Publishes the vault: commit, push, fast-forward or rebase, then the mirrors.

One job: turn local work into a published state without ever losing it. It commits
what was asked (or the tracked infra files), refuses to push to the engine's public
repository, fetches and compares heads, then pushes when ahead, fast-forwards when
behind and rebases when diverged (a failed rebase parks the local commits in
quarantine), tries again when another computer pushed in between, and finally updates the mirrors, reporting a mirror failure without
invalidating the primary.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import git_ops_run, secret_shapes
from nexgen_core.git_ops_quarantine import quarantine_diverged_commits
from nexgen_core.git_ops_remote import assert_safe_git_refs, engine_upstream_remotes
from nexgen_core.git_ops_state import (
    auto_commit_infra_files,
    get_uncommitted_files,
    pending_changes,
    sent_without_names,
)
from nexgen_core.i18n import t

#: How many more times a push is tried when the remote advanced under it.
PUSH_RETRIES = 3


def fast_forward_merge(repo_dir: Path, remote: str = "origin", branch: str = "main") -> tuple[bool, str]:
    """Performs a safe fast-forward merge (--ff-only) when the state is BEHIND."""
    try:
        assert_safe_git_refs(remote, branch)
    except ValueError as exc:
        return False, t("Refusing unsafe git ref: {error}", error=exc)
    res = git_ops_run.run_git(repo_dir, "merge", "--ff-only", f"{remote}/{branch}")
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
    published = False

    # First, auto-commit any pending tracked infra files if no explicit files are provided
    if not files_to_commit and not commit_msg:
        auto_commit_infra_files(repo_dir)

    # The commit happens first, before any consideration of the remote.
    committed, error = _commit_selected_work(repo_dir, commit_msg, files_to_commit)
    if error is not None:
        return False, error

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

    heads, error = _fetch_and_resolve_heads(repo_dir, remote, branch, committed)
    if error is not None:
        return False, error
    lh, rh, mb = heads

    if lh != rh:
        error = _converge_with_remote(repo_dir, remote, branch, files_to_commit, committed, heads)
        if error is not None:
            return False, error
        published = mb != lh  # a fast-forward brings commits in and sends none out

    mirror_notes = _push_mirrors(repo_dir, remote, branch, mirrors)
    return _publish_summary(committed or published, mirror_notes)


def _commit_selected_work(
    repo_dir: Path, commit_msg: str | None, files_to_commit: list[str] | None,
) -> tuple[bool, str | None]:
    """Stages and commits what the caller named, or the pending infrastructure files when no file is named.

    Returns (committed, error message or None).
    """
    if not commit_msg:
        return False, None
    # Only what is not in the index yet: a staged deletion has no path left to add.
    to_add = files_to_commit or [path for path, status in pending_changes(repo_dir).items()
                                 if status[1] != " " and sent_without_names(path, status)]
    if to_add:
        add_res = git_ops_run.run_git(repo_dir, "add", "--", *to_add)
        if add_res.returncode != 0:
            return False, t("git add failed: {error}", error=add_res.stderr)

    # Check whether there's anything staged to commit
    paths = ["--", *files_to_commit] if files_to_commit else []
    staged_check = git_ops_run.run_git(repo_dir, "diff", "--cached", "--quiet", *paths)
    if staged_check.returncode not in (0, 1):
        return False, t("Could not inspect staged changes: {error}", error=staged_check.stderr)
    if staged_check.returncode == 1:
        commit_args = ["--only", *paths] if files_to_commit else []
        c_res = git_ops_run.run_git(repo_dir, "commit", "-m", commit_msg, *commit_args)
        if c_res.returncode != 0:
            return False, t("git commit failed: {error}", error=c_res.stderr)
        return True, None
    return False, None


def _fetch_and_resolve_heads(
    repo_dir: Path, remote: str, branch: str, committed: bool,
) -> tuple[tuple[str, str, str], str | None]:
    """Fetches, then reads local head, remote head and merge-base. Returns (heads, error message or None)."""
    # Fetch and verify before pushing
    fetch_res = git_ops_run.run_git(repo_dir, "fetch", "--prune", remote, branch)
    if fetch_res.returncode != 0:
        if committed:
            return ("", "", ""), t(
                "{remote} unreachable: the commit stays local, publish it later with 'nexgen vault push'",
                remote=remote,
            )
        return ("", "", ""), t("Could not reach {remote} for publishing", remote=remote)

    lh_r = git_ops_run.run_git(repo_dir, "rev-parse", branch)
    rh_r = git_ops_run.run_git(repo_dir, "rev-parse", f"{remote}/{branch}")
    mb_r = git_ops_run.run_git(repo_dir, "merge-base", branch, f"{remote}/{branch}")
    if lh_r.returncode != 0 or rh_r.returncode != 0 or mb_r.returncode != 0:
        # No unchecked string comparisons: an empty ref would fall through
        # to the divergence branch and rebase onto a ref that does not
        # exist (first push, deleted remote, shallow clone).
        if committed:
            return ("", "", ""), t(
                "{remote} unreachable or without branch {branch}: the commit stays local, publish it later with 'nexgen vault push'",
                remote=remote, branch=branch,
            )
        return ("", "", ""), t("Could not resolve {remote}/{branch} for publishing", remote=remote, branch=branch)
    return (lh_r.stdout.strip(), rh_r.stdout.strip(), mb_r.stdout.strip()), None


def _converge_with_remote(
    repo_dir: Path, remote: str, branch: str, files_to_commit: list[str] | None, committed: bool,
    heads: tuple[str, str, str],
) -> str | None:
    """Local and remote heads differ: reconcile them, again while another computer keeps pushing in between.

    Returns None once the branches agree, otherwise the message that stops the publication.
    """
    for attempt in range(PUSH_RETRIES + 1):
        error = _converge_once(repo_dir, remote, branch, files_to_commit, committed, heads)
        if error is None or attempt == PUSH_RETRIES:
            return error
        heads, unread = _fetch_and_resolve_heads(repo_dir, remote, branch, committed)
        lh, rh, mb = heads
        # Only a remote that advanced is worth another try: any other refusal would only repeat itself.
        if unread is not None or mb in (rh, lh) or (files_to_commit and not _only_our_commit(repo_dir, committed, rh)):
            return error
        if git_ops_run.run_git(repo_dir, "diff", "--name-only", "--diff-filter=U").stdout.strip():
            return error
    return error


def _only_our_commit(repo_dir: Path, committed: bool, remote_head: str) -> bool:
    """Whether rebasing moves nothing but the commit this publication made: no other commit, no unsaved work."""
    if not committed:
        return False
    ahead = git_ops_run.run_git(repo_dir, "rev-list", "--count", f"{remote_head}..HEAD")
    dirty = git_ops_run.run_git(repo_dir, "status", "--porcelain", "--untracked-files=no")
    return ahead.returncode == 0 and ahead.stdout.strip() == "1" and dirty.returncode == 0 and not dirty.stdout.strip()


def _converge_once(
    repo_dir: Path, remote: str, branch: str, files_to_commit: list[str] | None, committed: bool,
    heads: tuple[str, str, str],
) -> str | None:
    """Push when ahead, fast-forward when behind, else reconcile."""
    lh, rh, mb = heads
    if mb == rh:
        # We're ahead: normal push
        p_res = git_ops_run.run_git(repo_dir, "push", remote, branch)
        if p_res.returncode != 0:
            return t("Push to {remote} failed: {error}", remote=remote, error=p_res.stderr)
        return None
    if mb == lh:
        # We're behind: fast-forward
        ff_ok, ff_msg = fast_forward_merge(repo_dir, remote=remote, branch=branch)
        return None if ff_ok else ff_msg
    if not files_to_commit:
        return _rebase_or_quarantine(repo_dir, remote, branch)
    if _only_our_commit(repo_dir, committed, rh):
        return _rebase_our_commit(repo_dir, remote, branch)
    # An explicit-file caller did not authorize committing,
    # stashing, rebasing or quarantining another writer's work.
    return t(
        "{remote}/{branch} moved during publication. The selected commit stays local; "
        "resolve the divergence before retrying. Other staged work is unchanged.",
        remote=remote, branch=branch,
    )


def _rebase_our_commit(repo_dir: Path, remote: str, branch: str) -> str | None:
    """Replay the one commit just made on top of what arrived, and push it. A real conflict stops here."""
    rebase_res = git_ops_run.run_git(repo_dir, "rebase", f"{remote}/{branch}")
    if rebase_res.returncode != 0:
        clashing = git_ops_run.run_git(repo_dir, "diff", "--name-only", "--diff-filter=U").stdout.split("\n")
        if git_ops_run.run_git(repo_dir, "rebase", "--abort").returncode != 0:
            return t(
                "Rebase failed and could not be aborted cleanly: resolve the state by hand "
                "('git rebase --abort', 'git stash list'), then retry. Nothing was pushed."
            )
        return t(
            "Conflict: {files} changed both here and on {remote}/{branch}. Nothing was pushed; "
            "the commit stays local.",
            files=", ".join(name for name in clashing if name) or rebase_res.stderr.strip(),
            remote=remote, branch=branch,
        )
    p_res = git_ops_run.run_git(repo_dir, "push", remote, branch)
    if p_res.returncode != 0:
        return t("Push after rebase failed: {error}", error=p_res.stderr)
    return None


def _stash_unsaved_work(repo_dir: Path) -> bool:
    """Stashes tracked changes that are still unsaved. True only if a stash entry really appeared."""
    dirty = get_uncommitted_files(repo_dir)
    if not dirty:
        return False
    stash_before = git_ops_run.run_git(repo_dir, "stash", "list", "--format=%H").stdout
    stash_res = git_ops_run.run_git(repo_dir, "stash", "push", "-m", "nexgen-sync-auto-stash")
    # A stash entry either appeared or it did not: message
    # sniffing ("No local changes...") breaks across locales
    # and git versions, and a wrong True pops someone else's stash.
    stash_after = git_ops_run.run_git(repo_dir, "stash", "list", "--format=%H").stdout
    return stash_res.returncode == 0 and stash_after.strip() != stash_before.strip()


def _rebase_or_quarantine(repo_dir: Path, remote: str, branch: str) -> str | None:
    """Diverged: rebase onto the remote and push; if that fails, park the local commits in quarantine.

    Returns None when the rebased branch was pushed, otherwise the message that stops the publication.
    """
    # Divergence. Auto-commit any remaining infra files before rebase attempt
    auto_commit_infra_files(repo_dir)
    stashed = _stash_unsaved_work(repo_dir)

    rebase_res = git_ops_run.run_git(repo_dir, "rebase", f"{remote}/{branch}")
    if rebase_res.returncode == 0:
        if stashed:
            pop_res = git_ops_run.run_git(repo_dir, "stash", "pop")
            if pop_res.returncode != 0:
                return t(
                    "Rebase succeeded but restoring the stashed changes failed: resolve the conflict, then push with 'nexgen vault push'. "
                    "Nothing was pushed; the work is in 'git stash list'."
                )
        p_res = git_ops_run.run_git(repo_dir, "push", remote, branch)
        if p_res.returncode != 0:
            return t("Push after rebase failed: {error}", error=p_res.stderr)
        return None
    return _abort_rebase_and_quarantine(repo_dir, remote, branch, stashed)


def _abort_rebase_and_quarantine(repo_dir: Path, remote: str, branch: str, stashed: bool) -> str:
    """The rebase failed: abort it, give the stash back, quarantine the diverged commits. Always a stop message."""
    abort_res = git_ops_run.run_git(repo_dir, "rebase", "--abort")
    if abort_res.returncode != 0:
        if stashed:
            git_ops_run.run_git(repo_dir, "stash", "pop")
        return t(
            "Rebase failed and could not be aborted cleanly: resolve the state by hand "
            "('git rebase --abort', 'git stash list'), then retry. Nothing was pushed."
        )
    if stashed:
        pop_res = git_ops_run.run_git(repo_dir, "stash", "pop")
        if pop_res.returncode != 0:
            return t(
                "Rebase aborted and stashed changes could not be restored: resolve the conflict, "
                "then push with 'nexgen vault push'. Nothing was pushed; the work is in 'git stash list'."
            )
    # Isolate diverged commits to quarantine
    q_ok, _q_branch, q_msg = quarantine_diverged_commits(repo_dir, remote=remote, branch=branch)
    if q_ok:
        # The work is safe, but it is no longer on the branch and it
        # was not published. Reporting success here told a caller
        # (an agent closing a session, a script checking the exit
        # code) that a note had reached the remote when it had not.
        return t(
            "Not published: {detail} Reconcile the quarantine branch "
            "('nexgen vault quarantine --diff <branch>'), then publish again.",
            detail=q_msg,
        )
    return t("Data has diverged from {remote}: {reason}", remote=remote, reason=q_msg)


def _push_mirrors(repo_dir: Path, remote: str, branch: str, mirrors: list[str] | None) -> list[str]:
    """Mirror update (best effort, but reported: a silent mirror failure
    means the backup drifts for weeks until someone diffs it by hand)."""
    mirror_notes: list[str] = []
    if mirrors:
        seen: set[str] = set()
        for mirror in mirrors:
            if mirror in seen or mirror == remote:
                continue
            seen.add(mirror)
            note = _push_one_mirror(repo_dir, mirror, branch)
            if note is not None:
                mirror_notes.append(note)
    return mirror_notes


def _push_one_mirror(repo_dir: Path, mirror: str, branch: str) -> str | None:
    """Pushes the branch to one mirror. Returns the note to report if it was not updated, else None."""
    m_res = git_ops_run.run_git(repo_dir, "push", mirror, branch)
    if m_res.returncode != 0:
        # A plain push failed: the mirror may just be behind (safe
        # to overwrite) or diverged with commits pushed directly to
        # it (backup-only work that a force push would destroy).
        # Fetch first (ref update only, never touches work), then
        # count mirror-only commits before deciding.
        git_ops_run.run_git(repo_dir, "fetch", "--prune", mirror, branch)
        uniq = git_ops_run.run_git(repo_dir, "rev-list", "--count", f"{branch}..{mirror}/{branch}")
        try:
            mirror_only = int((uniq.stdout or "").strip())
        except ValueError:
            mirror_only = -1
        if mirror_only > 0:
            return t(
                "mirror {mirror} diverged with {count} unique commit(s); NOT overwritten "
                "(primary is safe) -- merge them by hand, then retry",
                mirror=mirror, count=mirror_only,
            )
        if mirror_only < 0:
            return t(
                "mirror {mirror} not updated (could not inspect divergence); primary is safe, retry later",
                mirror=mirror,
            )
        m_res = git_ops_run.run_git(repo_dir, "push", "--force-with-lease", mirror, branch)
    if m_res.returncode != 0:
        detail = (m_res.stderr or "").strip().splitlines()
        return t(
            "mirror {mirror} not updated ({error}); primary is safe, retry the mirror later",
            mirror=mirror, error=detail[-1] if detail else f"exit {m_res.returncode}",
        )
    return None


def _publish_summary(did_something: bool, mirror_notes: list[str]) -> tuple[bool, str]:
    """The one-line outcome of a publication that did not stop."""
    if did_something:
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
