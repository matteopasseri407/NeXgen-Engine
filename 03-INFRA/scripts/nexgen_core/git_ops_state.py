"""What state a git checkout is in, and the small reads behind that verdict.

One job: look at a repository and say whether it is fresh, behind, ahead, diverged,
dirty, on the wrong branch, conflicted or unreachable (`inspect_git_state`), plus the
reads that answer it (current branch, tracked changes, untracked infra files, a
rebase or merge in progress, the oldest unpublished commit) and the infra-file
classification used to auto-commit infra work. It only reads, except
`auto_commit_infra_files`, which commits tracked infra files so they cannot block a sync.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from nexgen_core import git_ops_run
from nexgen_core.git_ops_remote import assert_safe_git_refs
from nexgen_core.i18n import t


#: Set by `nexgen update` for the sync and the doctor it runs: a note somebody is writing neither stops the update nor
#: counts against it. Nothing is pulled or rebased around that work either; the next sync does it, as always.
DURING_UPDATE_ENV = "NEXGEN_DURING_UPDATE"


class GitState(str, Enum):
    FRESH = "fresh"
    LOCAL_ONLY = "local_only"
    WRONG_BRANCH = "wrong_branch"
    CONFLICTED = "conflicted"
    DIRTY = "dirty"
    REMOTE_MISSING = "remote_missing"
    FETCH_FAILED = "fetch_failed"
    AHEAD = "ahead"
    BEHIND = "behind"
    DIVERGED = "diverged"
    ERROR = "error"


@dataclass(frozen=True)
class GitStatusResult:
    state: GitState
    message: str
    branch: str = ""
    uncommitted_files: list[str] = field(default_factory=list)

    @property
    def allows_apply(self) -> bool:
        return self.state in {
            GitState.FRESH,
            GitState.LOCAL_ONLY,
            GitState.AHEAD,
            GitState.BEHIND,
            GitState.DIVERGED,
        }


INFRA_PATH_PREFIXES = (
    "03-INFRA/",
    "sync/",
    "mcp/",
    "skills/",
    "permissions/",
    "hooks/",
    "AGENTS.md",
    "USER-PROFILE.md",
    "00-START-HERE.md",
)


def is_infra_file(filepath: str) -> bool:
    """True if filepath is a known infrastructure, configuration, or instruction file.

    Matched on real path structure, not substrings: ``docs/mcp/note.md``
    or ``backup/AGENTS.md.bak`` are user files that merely contain an infra
    token, and auto-committing them would publish work the user never chose
    to commit. Directories match only at the repository root; the three
    pointer files match by exact basename anywhere.
    """
    norm = filepath.replace("\\", "/")
    # A leading "./" is a spelling, not a character set: lstrip("./") also ate
    # the dot of ".sync/" or ".hooks/" and made hidden directories look like
    # the infrastructure directories the guard commits on its own.
    while norm.startswith("./"):
        norm = norm[2:]
    for prefix in INFRA_PATH_PREFIXES:
        if prefix.endswith("/"):
            if norm == prefix.rstrip("/") or norm.startswith(prefix):
                return True
        elif Path(norm).name == prefix:
            return True
    return False


def auto_commit_infra_files(
    repo_dir: Path,
    commit_msg: str = "sync(auto): save uncommitted infra files before sync",
) -> tuple[bool, list[str]]:
    """Automatically stages and commits modified tracked infra files so they don't block sync."""
    dirty = get_uncommitted_files(repo_dir)
    infra_dirty = [f for f in dirty if is_infra_file(f)]
    if not infra_dirty:
        return True, []

    add_res = git_ops_run.run_git(repo_dir, "add", "--", *infra_dirty)
    if add_res.returncode != 0:
        return False, []
    c_res = git_ops_run.run_git(repo_dir, *git_ops_run.stand_in_identity(repo_dir), "commit", "-m", commit_msg, "--only", "--", *infra_dirty)
    if c_res.returncode != 0:
        return False, []
    return True, infra_dirty


def oldest_unpublished_commit_timestamp(repo_dir: Path, remote: str, branch: str) -> float | None:
    """Unix timestamp (commit time) of the oldest commit not yet published to
    `remote`. None if there's no commit ahead, or if git can't determine it
    (missing branch/remote, invalid refname)."""
    try:
        assert_safe_git_refs(remote, branch)
    except ValueError:  # nexgen: allow reason="an unsafe ref has no publishable commits: None is the documented answer"
        return None
    res = git_ops_run.run_git(repo_dir, "log", "--reverse", "-1", "--format=%ct", f"{remote}/{branch}..HEAD")
    if res.returncode != 0:
        return None
    line = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
    if not line.isdigit():
        return None
    return float(line)


def get_current_branch(repo_dir: Path) -> str:
    """Returns the current branch name, or an empty string if detached."""
    r = git_ops_run.run_git(repo_dir, "symbolic-ref", "--quiet", "--short", "HEAD")
    if r.returncode == 0:
        return r.stdout.strip()
    return ""


def get_untracked_infra_files(repo_dir: Path) -> list[str]:
    """New files nobody staged that live under infra paths.

    Tracked-only accounting keeps scratch files out of the cycle, but a new
    file under ``03-INFRA/`` is almost certainly intentional config — and
    today it is never committed, never pushed, while every report says the
    machine is aligned. Listed (not auto-committed): publishing unknown
    files on its own would be worse than asking.
    """
    r = git_ops_run.run_git(repo_dir, "ls-files", "--others", "--exclude-standard", "-z")
    if r.returncode != 0 or not r.stdout:
        return []
    return sorted(
        path for path in r.stdout.split("\0")
        if path and is_infra_file(path)
    )


def get_uncommitted_files(repo_dir: Path) -> list[str]:
    """The tracked files with changes not yet committed.

    Untracked files are deliberately left out: a new file nobody has staged
    yet is not work at risk, and treating it as such would block the cycle
    over every scratch file left in the folder.
    Parsed NUL-separated (``-z``): spaces, quotes, non-ASCII and renames
    (``R  new<NUL>old``) survive verbatim instead of arriving as one
    ``"old -> new"`` string no git command accepts.
    """
    r = git_ops_run.run_git(repo_dir, "status", "--porcelain=v1", "-z", "--untracked-files=no")
    if r.returncode != 0 or not r.stdout:
        return []
    files: list[str] = []
    chunks = r.stdout.split("\0")
    index = 0
    while index < len(chunks):
        entry = chunks[index]
        index += 1
        if len(entry) <= 3:
            continue
        status, path = entry[:2], entry[3:]
        if status[0] == "R" or status[1] == "R":
            # Rename entry is followed by the source path; the worktree path
            # (what `git add --` wants) is the first one.
            if index < len(chunks) and chunks[index]:
                index += 1
        if path:
            files.append(path)
    return files


#: Registries an engine command writes and then asks to publish: sent even when git does not track them yet.
_ENGINE_WRITTEN = ("03-INFRA/agent-universal-layer/mcp/spaces.yaml",)


def pending_changes(repo_dir: Path, files: list[str] | None = None) -> dict[str, str]:
    """Every path git reports as not committed, new files included, with its two status letters."""
    paths = ["--", *files] if files else []
    r = git_ops_run.run_git(repo_dir, "status", "--porcelain=v1", "-z", "--untracked-files=all", *paths)
    found: dict[str, str] = {}
    chunks = iter((r.stdout or "").split("\0") if r.returncode == 0 else [])
    for entry in chunks:
        if len(entry) <= 3:
            continue
        found[entry[3:]] = entry[:2]
        if "R" in entry[:2]:
            next(chunks, None)  # the source path of a rename
    return found


def sent_without_names(path: str, status: str) -> bool:
    """Whether a publish that names no file takes this change: staged by a person, or infrastructure."""
    if status == "??":
        return path in _ENGINE_WRITTEN
    return status[0] != " " or is_infra_file(path)


def check_conflicts_or_rebase(repo_dir: Path) -> str | None:
    """Checks whether a rebase or merge is in progress."""
    git_dir_r = git_ops_run.run_git(repo_dir, "rev-parse", "--git-dir")
    if git_dir_r.returncode != 0:
        return None
    git_dir = Path(git_dir_r.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = repo_dir / git_dir

    if (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists():
        return t("a git rebase is in progress in the vault: run 'git rebase --abort' before continuing")
    if (git_dir / "MERGE_HEAD").exists():
        return t("a git merge is in progress in the vault: run 'git merge --abort' before continuing")
    if (git_dir / "CHERRY_PICK_HEAD").exists():
        return t("a git cherry-pick is in progress in the vault: resolve it before continuing")
    if (git_dir / "REVERT_HEAD").exists():
        return t("a git revert is in progress in the vault: resolve it before continuing")
    return None


def inspect_git_state(
    repo_dir: Path,
    expected_branch: str = "main",
    remote: str = "origin",
    allow_offline: bool = False
) -> GitStatusResult:
    """Full Git state inspection, per the transactional contract."""
    if remote in ("local", "none"):
        return GitStatusResult(GitState.LOCAL_ONLY, t("Local-Only mode"), expected_branch)
    try:
        assert_safe_git_refs(remote, expected_branch)
    except ValueError as exc:
        return GitStatusResult(GitState.ERROR, t("Unsafe git ref: {error}", error=exc), expected_branch)

    verdict, curr_branch = _checkout_verdict(repo_dir, expected_branch)
    if verdict is not None:
        return verdict
    verdict = _reachability_verdict(repo_dir, expected_branch, remote, allow_offline, curr_branch)
    if verdict is not None:
        return verdict
    return _compare_with_remote(repo_dir, expected_branch, remote, curr_branch)


def _checkout_verdict(repo_dir: Path, expected_branch: str) -> tuple[GitStatusResult | None, str]:
    """Steps 1-3: pending operations, wrong branch, unsaved files. Returns (verdict or None, current branch)."""
    # 1. Conflicts or pending operations
    conflict_msg = check_conflicts_or_rebase(repo_dir)
    if conflict_msg:
        return GitStatusResult(GitState.CONFLICTED, conflict_msg, expected_branch), ""

    # 2. Branch check
    curr_branch = get_current_branch(repo_dir)
    if not curr_branch or curr_branch != expected_branch:
        found = curr_branch or t("detached HEAD")
        return GitStatusResult(
            GitState.WRONG_BRANCH,
            t("Current branch '{found}', expected '{expected}'", found=found, expected=expected_branch),
            curr_branch
        ), curr_branch

    # 3. Uncommitted files (dirty)
    uncommitted = get_uncommitted_files(repo_dir)
    if uncommitted and os.environ.get(DURING_UPDATE_ENV) == "1":
        return GitStatusResult(
            GitState.FRESH, t("{count} unsaved files stay as they are during an update", count=len(uncommitted)), curr_branch, uncommitted,
        ), curr_branch
    if uncommitted:
        return GitStatusResult(
            GitState.DIRTY,
            t("Unsaved changes on {count} tracked files", count=len(uncommitted)),
            curr_branch,
            uncommitted
        ), curr_branch
    return None, curr_branch


def _reachability_verdict(
    repo_dir: Path, expected_branch: str, remote: str, allow_offline: bool, curr_branch: str,
) -> GitStatusResult | None:
    """Steps 4-5: the remote exists and a fetch from it works. None means keep going."""
    # 4. Check that the remote exists
    if git_ops_run.run_git(repo_dir, "remote", "get-url", remote).returncode != 0:
        if allow_offline:
            return GitStatusResult(GitState.FRESH, t("Offline manually allowed (remote missing)"), curr_branch)
        return GitStatusResult(
            GitState.REMOTE_MISSING,
            t("Authoritative remote '{remote}' not configured", remote=remote),
            curr_branch
        )

    # 5. Fetch from the remote
    fetch_res = git_ops_run.run_git(repo_dir, "fetch", "--prune", remote, expected_branch)
    if fetch_res.returncode != 0:
        if allow_offline:
            return GitStatusResult(GitState.FRESH, t("Offline manually allowed"), curr_branch)
        detail = (fetch_res.stderr or fetch_res.stdout).strip()
        ref = f"{remote}/{expected_branch}"
        msg = (
            t("Could not reach remote {ref}: {detail}", ref=ref, detail=detail)
            if detail else t("Could not reach remote {ref}", ref=ref)
        )
        return GitStatusResult(GitState.FETCH_FAILED, msg, curr_branch)
    return None


def _compare_with_remote(repo_dir: Path, expected_branch: str, remote: str, curr_branch: str) -> GitStatusResult:
    """Step 6: compare the local and the remote commits."""
    lh_res = git_ops_run.run_git(repo_dir, "rev-parse", expected_branch)
    rh_res = git_ops_run.run_git(repo_dir, "rev-parse", f"{remote}/{expected_branch}")

    if lh_res.returncode != 0:
        return GitStatusResult(GitState.ERROR, t("Local branch '{branch}' not found", branch=expected_branch), curr_branch)

    # If the remote branch doesn't exist yet (e.g. first push to a new repository)
    if rh_res.returncode != 0:
        return GitStatusResult(
            GitState.AHEAD,
            t("Local branch '{branch}' is not on {remote} yet", branch=expected_branch, remote=remote),
            curr_branch,
        )

    mb_res = git_ops_run.run_git(repo_dir, "merge-base", expected_branch, f"{remote}/{expected_branch}")
    if mb_res.returncode != 0:
        return GitStatusResult(
            GitState.ERROR,
            t("Error computing merge-base with {ref}", ref=f"{remote}/{expected_branch}"),
            curr_branch
        )

    lh, rh, mb = lh_res.stdout.strip(), rh_res.stdout.strip(), mb_res.stdout.strip()

    if lh == rh:
        return GitStatusResult(GitState.FRESH, t("Data already aligned"), curr_branch)
    elif mb == lh:
        return GitStatusResult(GitState.BEHIND, t("Remote {remote} has new commits (update available)", remote=remote), curr_branch)
    elif mb == rh:
        return GitStatusResult(GitState.AHEAD, t("Local branch has commits not yet sent to {remote}", remote=remote), curr_branch)
    else:
        return GitStatusResult(
            GitState.DIVERGED,
            t("Local branch has diverged from {remote} (manual resolution required)", remote=remote),
            curr_branch,
        )
