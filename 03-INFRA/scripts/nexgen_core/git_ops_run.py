"""Runs one git command safely: the single place the engine calls the git binary.

One job: wrap `git -C <repo> ...` with a timeout and captured UTF-8 output, and turn
a missing binary or a timeout into a failed `CompletedProcess` instead of an
exception. Every git module calls it as `git_ops_run.run_git`, so one patch point
replaces git for all of them.
"""
from __future__ import annotations

import subprocess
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
