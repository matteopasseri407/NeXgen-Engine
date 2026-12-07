"""Which finished Orca workspaces can go, with the proof, and their removal one at a time.

nexgen: one-job reason="judge each workspace as removable or kept, and remove the removable ones one by one"
One job: a workspace can go only when all of this holds: nobody is in it (no worker
with a terminal, no agent), `git status` is empty, no ignored file would be lost, and
its content is already in the integration branch (its head is there, or `git cherry`
finds every commit there as a patch). Whatever cannot be proven keeps the workspace,
with the reason. Removal is Orca's own, never forced; branches are never deleted.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path

from nexgen_core import orca_workspaces
from nexgen_core.git_ops_run import run_git
from nexgen_core.i18n import t
from nexgen_core.paths import is_inside

#: Tried in this order when `--into` names nothing.
INTEGRATION_REFS = ("origin/developer", "origin/HEAD", "origin/main", "origin/master")
#: A workspace that has one of these checked out is somebody's standing checkout.
STANDING_BRANCHES = ("developer", "main", "master")
#: Ignored folders a tool rebuilds by itself. Any other ignored file would be lost with the folder.
REBUILT = ("__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "node_modules", ".venv", ".tox")
#: Characters a Windows batch shim would read as its own syntax.
SHIM_UNSAFE = "&|<>^%\""


@dataclass
class Verdict:
    """One workspace: `removable`, `keep`, `removed` or `refused`, and why."""

    name: str
    id: str
    path: str
    branch: str
    head: str
    verdict: str
    reason: str
    shells: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def _out(path: Path, *args: str) -> str | None:
    done = run_git(path, *args)
    return done.stdout.strip() if done.returncode == 0 else None


def integration_ref(path: Path, into: str | None) -> str | None:
    """The branch a workspace's content has to be in, or None when there is none to compare with."""
    for ref in (into,) if into else INTEGRATION_REFS:
        if _out(path, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"):
            return ref
    return None


def merged_proof(path: Path, ref: str) -> tuple[bool, str]:
    """Whether the workspace's content is already in `ref`, and how that is known."""
    if run_git(path, "merge-base", "--is-ancestor", "HEAD", ref).returncode == 0:
        return True, t("its head is already in {ref}", ref=ref)
    merges = _out(path, "rev-list", "--merges", f"{ref}..HEAD")
    patches = _out(path, "cherry", ref, "HEAD")
    if merges is None or patches is None:
        return False, t("git could not compare it with {ref}", ref=ref)
    missing = [line for line in patches.splitlines() if line.startswith("+")]
    if missing:
        return False, t("{count} commit(s) are not in {ref}", count=len(missing), ref=ref)
    if merges:
        return False, t("it has a merge commit that is not in {ref}", ref=ref)
    return True, t("every commit is already in {ref} as a patch", ref=ref)


def ignored_leftovers(path: Path) -> list[str] | None:
    """The ignored files that nothing would rebuild; None when git cannot list them."""
    listed = run_git(path, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    if listed.returncode:
        return None
    return [name for name in listed.stdout.split("\0") if name and not name.endswith(".pyc")
            and not any(part in REBUILT or part.endswith(".egg-info") for part in name.split("/"))]


def _git_state(path: Path, into: str | None) -> tuple[bool, str]:
    """(it can go, the proof or the reason it stays) as far as the folder's own git says."""
    dirs = _out(path, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
    if dirs is None:
        return False, t("not a git checkout")
    own, common = dirs.splitlines()
    if Path(own) == Path(common):
        return False, t("it is the main checkout of its repository")
    branch = _out(path, "rev-parse", "--abbrev-ref", "HEAD")
    if branch in STANDING_BRANCHES:
        return False, t("it holds the {branch} branch", branch=branch)
    # --no-optional-locks: a listing must not take the index lock of a checkout somebody may be using.
    status = _out(path, "--no-optional-locks", "status", "--porcelain", "--untracked-files=normal")
    if status is None:
        return False, t("git status failed")
    if status:
        return False, t("{count} file(s) not committed", count=len(status.splitlines()))
    leftovers = ignored_leftovers(path)
    if leftovers is None:
        return False, t("git could not list its ignored files")
    if leftovers:
        return False, t("ignored files would be lost: {names}", names=", ".join(leftovers[:3]))
    ref = integration_ref(path, into)
    if ref is None:
        return False, t("no integration branch to compare with (name it with --into)")
    return merged_proof(path, ref)


def judge(row: dict, inside: orca_workspaces.Occupancy, into: str | None, binary: str) -> Verdict:
    """The verdict for one row of `orca worktree ps`."""
    path = str(row.get("path") or "")
    worktree_id = str(row.get("worktreeId") or "")
    branch = str(row.get("branch") or "").removeprefix("refs/heads/")
    verdict = Verdict(name=str(row.get("displayName") or Path(path).name or worktree_id), id=worktree_id,
                      path=path, branch=branch, head="", verdict="keep", reason="",
                      shells=inside.shells.get(orca_workspaces.key(worktree_id), 0))
    folder = Path(path)
    if row.get("workspaceKind") != "git":
        verdict.reason = t("a folder workspace, never removed here")
    elif row.get("isMainWorktree"):
        verdict.reason = t("the main workspace, never removed here")
    elif row.get("hostId") != "local":
        verdict.reason = t("it lives on another computer: run this there")
    elif row.get("isPinned"):
        verdict.reason = t("it is pinned")
    elif inside.reason(row):
        verdict.reason = inside.reason(row)
    elif not path or not folder.is_dir():
        verdict.reason = t("its folder is not on this computer")
    elif is_inside(Path.cwd(), folder):
        verdict.reason = t("this command is running inside it")
    elif binary.lower().endswith((".cmd", ".bat")) and any(c in worktree_id for c in SHIM_UNSAFE):
        verdict.reason = t("its path has characters the Orca launcher cannot take: remove it from the app")
    else:
        verdict.head = _out(folder, "rev-parse", "--short=8", "HEAD") or ""
        can_go, verdict.reason = _git_state(folder, into)
        verdict.verdict = "removable" if can_go else "keep"
    return verdict


def survey(binary: str, into: str | None, workers: set[str] | None = None) -> list[Verdict]:
    """Every workspace with its verdict. Reads only."""
    if workers is None:
        workers = orca_workspaces.open_workers(binary)
    inside = orca_workspaces.occupancy(binary, workers)
    return [judge(row, inside, into, binary) for row in orca_workspaces.workspaces(binary)]


def refresh(verdicts_of: list[Verdict]) -> list[str]:
    """Fetch once per repository, so "already merged" is judged on today's branch. Returns what failed."""
    failed, seen = [], set()
    for item in verdicts_of:
        folder = Path(item.path)
        if not item.head or not folder.is_dir():
            continue
        common = _out(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common is None or common in seen:
            continue
        seen.add(common)
        if _out(folder, "remote") and run_git(folder, "fetch", "--quiet", "origin", timeout=120).returncode:
            failed.append(common)
    return failed


def apply(binary: str, into: str | None) -> tuple[list[Verdict], list[str]]:
    """Remove the removable workspaces one at a time; each is judged again just before its turn."""
    workers = orca_workspaces.open_workers(binary)
    stale = refresh(survey(binary, into, workers))
    results = survey(binary, into, workers)
    silent = ""  # once Orca stops answering nothing else goes, and what already went is still reported
    for index, item in enumerate(results):
        if item.verdict != "removable":
            continue
        if silent:
            item.verdict, item.reason = "keep", silent
            continue
        try:
            inside = orca_workspaces.occupancy(binary, orca_workspaces.open_workers(binary))
            row = next((r for r in orca_workspaces.workspaces(binary) if str(r.get("worktreeId")) == item.id), None)
        except orca_workspaces.OrcaSilent as exc:
            silent = str(exc)
            item.verdict, item.reason = "refused", silent
            continue
        if row is None:
            item.verdict, item.reason = "keep", t("Orca no longer lists it")
            continue
        results[index] = now = judge(row, inside, into, binary)
        if now.verdict != "removable":
            continue
        ok, said = orca_workspaces.remove(binary, now.id)
        if ok and not os.path.isdir(now.path):
            now.verdict = "removed"
        else:
            now.verdict = "refused"
            now.reason = said or t("Orca answered, but the folder is still there")
    return results, stale
