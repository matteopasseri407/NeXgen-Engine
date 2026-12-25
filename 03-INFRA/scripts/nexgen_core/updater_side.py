"""Prepares, in a checkout of its own, the commit the engine's folder will move to.

One job: joining histories away from the person's folder. An update joins the new version with what the person saved;
a way back lays what was saved meanwhile on the version before. Both happen in a throwaway checkout inside the state
directory, so a conflict, a failure or a kill leaves the person's folder exactly as it was: it moves afterwards, in one
step, and only to a finished commit. Each function takes the `updater` module's view first.
"""
from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

from nexgen_core import git_ops_run
from nexgen_core.updater_errors import InTheWay, UpdateError
from nexgen_core.updater_tree import holds, names

FOLDER = "update-side"


def _options(u, repo: Path, state_dir: Path) -> list[str]:
    """No hook of the person runs here, and a machine that never told git a name uses the engine's, for this commit only."""
    return ["-c", f"core.hooksPath={(state_dir / 'no-hooks').as_posix()}", *git_ops_run.stand_in_identity(repo, u._git)]


def forget(u, repo: Path, state_dir: Path) -> None:
    """Removes the throwaway checkout, a killed run's included."""
    side = state_dir / FOLDER
    if side.exists():
        u._git(repo, "worktree", "remove", "--force", "--force", str(side), check=False)
        shutil.rmtree(side, ignore_errors=True)


@contextlib.contextmanager
def _checkout(u, repo: Path, state_dir: Path, start: str) -> Iterator[tuple[Path, list[str]]]:
    options, side = _options(u, repo, state_dir), state_dir / FOLDER
    state_dir.mkdir(parents=True, exist_ok=True)
    forget(u, repo, state_dir)
    try:
        u._git(repo, *options, "worktree", "add", "--quiet", "--force", "--detach", str(side), start)
        yield side, options
    finally:
        forget(u, repo, state_dir)


def _head(u, repo: Path) -> str:
    return u._git(repo, "rev-parse", "HEAD").stdout.strip()


def _take(u, side: Path, commit: str, paths: list[str]) -> None:
    """Gives each path the content it has in `commit`, or none when `commit` has none."""
    for path in paths:
        if holds(u._git, side, commit, path):
            u._git(side, "--literal-pathspecs", "checkout", "-q", commit, "--", path)
        else:
            u._git(side, "--literal-pathspecs", "rm", "-q", "-f", "--ignore-unmatch", "--", path)


def _unresolved(u, side: Path) -> list[str]:
    return names(u._git, side, "diff", "--name-only", "--diff-filter=U", "-z")


def joined(u, repo: Path, state_dir: Path, target: str) -> str:
    """The commit that carries both the person's saved work and `target`. The folder is not touched.

    When both changed the same lines the person's file is named and the update stops, unless that file is no longer in
    the folder: then the person moved it away, as they were told to, and the new version's takes its place.
    """
    if u._is_ancestor(repo, target):
        return u._git(repo, "rev-parse", f"{target}^{{commit}}").stdout.strip()
    with _checkout(u, repo, state_dir, "HEAD") as (side, options):
        merge = u._git(side, *options, "merge", "--no-edit", target, check=False)
        if merge.returncode and _unresolved(u, side):
            # Once more without following renames: the conflict is then on the name the person knows.
            u._git(side, "merge", "--abort")
            merge = u._git(side, *options, "merge", "--no-edit", "-X", "no-renames", target, check=False)
        if merge.returncode:
            both = _unresolved(u, side)
            if not both:
                raise UpdateError(f"the new version could not be prepared: {(merge.stderr or merge.stdout).strip()}")
            base = u._git(repo, "merge-base", "HEAD", target).stdout.strip()
            standing = [path for path in both if os.path.lexists(repo / path)
                        or not (holds(u._git, repo, "HEAD", path) or holds(u._git, repo, base, path))]
            if standing:
                raise InTheWay(standing, repo)
            _take(u, side, target, both)
            u._git(side, *options, "commit", "-q", "--no-edit")
        return _head(u, side)


def replayed(u, repo: Path, state_dir: Path, commits: list[str], *, onto: str, since: str) -> str:
    """`onto` followed by `commits`, oldest first, with every file they touched exactly as the folder's history has it.

    `since` is the commit those were made on. Where the two versions of the engine disagree the person's side wins, and a
    last commit covers what a merge of theirs, which cannot be replayed, had brought.
    """
    now = _head(u, repo)
    with _checkout(u, repo, state_dir, onto) as (side, options):
        options = [*options, "-c", "commit.gpgsign=false"]  # a key that wants a passphrase must not block the way back
        for commit in commits:
            picked = u._git(side, *options, "cherry-pick", "--allow-empty", "--keep-redundant-commits", "-X", "theirs", commit, check=False)
            if picked.returncode:
                _take(u, side, commit, _unresolved(u, side))
                u._git(side, *options, "commit", "-q", "--allow-empty", "--no-verify", "-C", commit)
        theirs = set(names(u._git, repo, "diff", "--name-only", "--no-renames", "-z", since, now))
        _take(u, side, now, [path for path in names(u._git, side, "diff", "--name-only", "--no-renames", "-z", "HEAD", now) if path in theirs])
        if names(u._git, side, "diff", "--cached", "--name-only", "-z"):
            u._git(side, *options, "commit", "-q", "--no-verify", "-m", "Keep what was saved during the update")
        return _head(u, side)
