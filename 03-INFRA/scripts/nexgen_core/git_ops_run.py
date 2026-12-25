"""Runs one git command safely: the single place the engine calls the git binary.

One job: wrap `git -C <repo> ...` with a timeout and captured UTF-8 output, and turn
a missing binary or a timeout into a failed `CompletedProcess` instead of an
exception. Every git module calls it as `git_ops_run.run_git`, so one patch point
replaces git for all of them.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from nexgen_core.processes import no_window_kwargs


def run_git(repo_dir: Path, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    """Safely runs a git command with a timeout and captured output."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
            check=False,
            **no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(["git", *args], 1, "", str(exc))


def stand_in_identity(repo_dir: Path, git: Callable | None = None) -> list[str]:
    """The options that let one git command commit on a machine that never told git who it is; none when it did.

    Options of that one command, never the person's configuration: the day they set a name, theirs is used.
    `git` is the caller's own runner; one that raises on failure takes `check=False`.
    """
    known = git(repo_dir, "var", "GIT_COMMITTER_IDENT", check=False) if git else run_git(repo_dir, "var", "GIT_COMMITTER_IDENT")
    return [] if known.returncode == 0 else ["-c", "user.name=NeXgen Engine", "-c", "user.email=nexgen@localhost"]
