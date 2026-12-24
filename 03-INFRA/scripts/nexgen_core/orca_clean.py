"""Which finished Orca workspaces can go, with the proof, and their removal one at a time.

nexgen: one-job reason="judge each workspace as removable or kept, and remove the removable ones one by one"
One job: a workspace can go only when all of this holds: nobody is in it (no worker
with a terminal, no agent), no running process uses its folder, `git status` is empty,
no ignored file would be lost, and its content is already in the integration branch (its head is there, a commit
there has exactly the same files, or `git cherry` finds every commit there as a patch) or a branch `origin` has
right now holds its head; in that last case it is not merged yet, so it goes only if an agent created it and it has
been left alone for a day. A finished worker's chat,
still listed, is nobody (`orca_finished`). Whatever cannot be proven keeps the workspace,
with the reason. Removal is Orca's own, never forced; branches are never deleted.
"""
from __future__ import annotations

import functools
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from nexgen_core import clean_keep, folder_users, orca_workspaces
from nexgen_core.git_ops_run import run_git
from nexgen_core.i18n import t
from nexgen_core.paths import is_inside

#: Tried in this order when `--into` names nothing.
INTEGRATION_REFS = ("origin/developer", "origin/HEAD", "origin/main", "origin/master")
#: How long an unmerged workspace must have been left alone before it can go.
UNMERGED_IDLE_HOURS = 24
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


def same_content_commit(path: Path, ref: str) -> str:
    """A commit of `ref` with exactly the files of this head: how a branch rebuilt as one commit is known.

    A commit the head itself descends from does not count: going back to an older state is
    work of its own, still to be merged.
    """
    tree = _out(path, "rev-parse", "HEAD^{tree}")
    for line in (_out(path, "log", "--format=%H %T", ref) or "").splitlines():
        commit, _, other = line.partition(" ")
        if other == tree and run_git(path, "merge-base", "--is-ancestor", commit, "HEAD").returncode == 1:
            return commit[:8]
    return ""


def merged_proof(path: Path, ref: str) -> tuple[bool, str]:
    """Whether the workspace's content is already in `ref`, and how that is known."""
    if run_git(path, "merge-base", "--is-ancestor", "HEAD", ref).returncode == 0:
        return True, t("its head is already in {ref}", ref=ref)
    same = same_content_commit(path, ref)
    if same:
        return True, t("its content is identical to commit {commit} of {ref}", commit=same, ref=ref)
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


def on_origin(path: Path) -> str:
    """The branch `origin` has right now that holds this head, or an empty string.

    The local copies of origin's branches name the candidates in one command, however many branches there
    are. Then origin is asked, because one deleted or rewritten there proves nothing.
    """
    local = run_git(path, "for-each-ref", "--contains", "HEAD", "--format=%(objectname) %(refname:lstrip=3)",
                    "refs/remotes/origin")
    held = {name: sha for sha, _, name in (line.partition(" ") for line in local.stdout.splitlines())}
    held.pop("HEAD", None)
    # A clone that fetches only some branches keeps no copy of the others: then only origin can name them.
    narrow = "refs/heads/*:" not in (_out(path, "config", "--get-all", "remote.origin.fetch") or "") if not held else False
    if local.returncode or not (held or narrow):
        return ""
    listed = run_git(path, "ls-remote", "--heads", "origin", timeout=60)
    if listed.returncode:
        return ""
    there = {ref.removeprefix("refs/heads/"): sha
             for sha, _, ref in (line.partition("\t") for line in listed.stdout.splitlines())}
    for name, sha in held.items():
        if there.get(name) == sha:
            return name
    head = _out(path, "rev-parse", "HEAD")
    for name, sha in there.items():
        if sha == head:
            return name
    for name in held:  # it moved there since the last fetch: it counts only if it still holds the head
        if name in there and run_git(path, "merge-base", "--is-ancestor", "HEAD", there[name]).returncode == 0:
            return name
    return ""


def still_wanted(row: dict, branch: str) -> str:
    """Why a workspace whose work is safe on `branch` but not merged may still be waited for, or "".

    It goes only when Orca says an agent created it and nothing happened in it for a day: a person
    who opened a pull request in the evening finds the workspace again in the morning. A missing
    fact keeps it.
    """
    owner, last = row.get("botOwner"), row.get("lastActivityAt")
    safe = {"branch": branch}
    if not isinstance(owner, dict) or owner.get("how") != "created":
        return t("its commits are safe on origin/{branch}, but you opened it", **safe)
    if not isinstance(last, (int, float)) or last <= 0:
        return t("its commits are safe on origin/{branch}, but Orca does not say when it was last used", **safe)
    if time.time() - last / 1000 < UNMERGED_IDLE_HOURS * 3600:
        return t("its commits are safe on origin/{branch}, but it was used in the last 24 hours", **safe)
    return ""


def ignored_leftovers(path: Path) -> list[str] | None:
    """The ignored files that nothing would rebuild; None when git cannot list them."""
    listed = run_git(path, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    if listed.returncode:
        return None
    return [name for name in listed.stdout.split("\0") if name and not name.endswith(".pyc")
            and not any(part in REBUILT or part.endswith(".egg-info") for part in name.split("/"))]


def _git_state(path: Path, into: str | None) -> tuple[bool, str, str]:
    """(it can go, the proof or the reason it stays, the origin branch) as far as the folder's own git says.

    The branch is named only when it is the whole proof: the work is saved there and not merged yet.
    """
    dirs = _out(path, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
    if dirs is None:
        return False, t("not a git checkout"), ""
    own, common = dirs.splitlines()
    if Path(own) == Path(common):
        return False, t("it is the main checkout of its repository"), ""
    branch = _out(path, "rev-parse", "--abbrev-ref", "HEAD")
    if branch in STANDING_BRANCHES:
        return False, t("it holds the {branch} branch", branch=branch), ""
    # --no-optional-locks: a listing must not take the index lock of a checkout somebody may be using.
    status = _out(path, "--no-optional-locks", "status", "--porcelain", "--untracked-files=normal")
    if status is None:
        return False, t("git status failed"), ""
    if status:
        return False, t("{count} file(s) not committed", count=len(status.splitlines())), ""
    leftovers = ignored_leftovers(path)
    if leftovers is None:
        return False, t("git could not list its ignored files"), ""
    if leftovers:
        return False, t("ignored files would be lost: {names}", names=", ".join(leftovers[:3])), ""
    ref = integration_ref(path, into)
    if ref is None:
        return False, t("no integration branch to compare with (name it with --into)"), ""
    merged, proof = merged_proof(path, ref)
    pushed = "" if merged else on_origin(path)
    if pushed:
        return True, t("its commits are already on origin/{branch}", branch=pushed), pushed
    return merged, proof, ""


def processes_now() -> list[folder_users.Process] | str:
    """The running processes, or why they cannot be listed."""
    try:
        return folder_users.running()
    except folder_users.Unreadable as exc:
        return str(exc)


def in_use(folder: Path, processes: list[folder_users.Process] | str) -> str:
    """Why a process keeps this folder, or an empty string when none does."""
    if isinstance(processes, str):
        return t("the running processes could not be checked: {why}", why=processes)
    users = folder_users.using(folder, processes)
    if not users:
        return ""
    named = ", ".join(f"{p.name} (pid {p.pid})" for p in users[:3])
    return t("running processes use its folder: {names}", names=named + (f" +{len(users) - 3}" if users[3:] else ""))


def judge(row: dict, inside: orca_workspaces.Occupancy, into: str | None, binary: str,
          processes: Callable[[], list[folder_users.Process] | str] = processes_now,
          keep: tuple[str, ...] = ()) -> Verdict:
    """The verdict for one row of `orca worktree ps`. `processes` is asked only for one that could go."""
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
    elif clean_keep.covers(keep, path):
        verdict.reason = t("it is on this machine's keep list")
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
        can_go, verdict.reason, unmerged = _git_state(folder, into)
        waiting = still_wanted(row, unmerged) if unmerged else ""
        if waiting:
            can_go, verdict.reason = False, waiting
        held = in_use(folder, processes()) if can_go else ""
        if held:
            can_go, verdict.reason = False, held
        verdict.verdict = "removable" if can_go else "keep"
    return verdict


def survey(binary: str, into: str | None, workers: orca_workspaces.Workers | None = None,
           keep: tuple[str, ...] = ()) -> list[Verdict]:
    """Every workspace with its verdict. Reads only."""
    if workers is None:
        workers = orca_workspaces.open_workers(binary)
    inside = orca_workspaces.occupancy(binary, workers)
    once = functools.cache(processes_now)  # one look at the processes for the whole listing
    return [judge(row, inside, into, binary, once, keep) for row in orca_workspaces.workspaces(binary)]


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


def apply(binary: str, into: str | None, keep: tuple[str, ...] = ()) -> tuple[list[Verdict], list[str]]:
    """Remove the removable workspaces one at a time; each is judged again just before its turn."""
    workers = orca_workspaces.open_workers(binary)
    stale = refresh(survey(binary, into, workers, keep))
    results = survey(binary, into, workers, keep)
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
        results[index] = now = judge(row, inside, into, binary, keep=keep)
        if now.verdict != "removable":
            continue
        ok, said = orca_workspaces.remove(binary, now.id)
        if not os.path.isdir(now.path):  # gone is gone, also when Orca's own cleanup got there first
            now.verdict = "removed"
        else:
            now.verdict = "refused"
            now.reason = said or t("Orca answered, but the folder is still there")
    return results, stale
