#!/usr/bin/env python3
"""Contributor gate: the existing Ruff baseline, the discipline gate (shell, per-commit tests,
size alarm), then sandboxed pytest.

Optional arguments are forwarded to pytest, for example a test file or -k.
Without arguments it runs the complete suite. It does not sync or release.
It runs below normal priority (NEXGEN_LOW_PRIORITY=0 keeps it normal).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from nexgen_core.processes import is_store_python, lower_priority, no_window_kwargs


def _resolve_python(root: Path) -> str:
    """The repo's own .venv when it exists, else the interpreter running this script.

    The running interpreter may be one without the dependencies (the Microsoft Store
    Python): the tests then run without PyYAML and report false failures. The venv the
    repo was set up with is the one that has them, so it is preferred.
    """
    for venv_python in (
        root / ".venv" / "bin" / "python",
        root / ".venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python3",
    ):
        if venv_python.is_file() and os.access(venv_python, os.X_OK):
            return str(venv_python)
    return sys.executable


def main() -> int:
    lower_priority()  # ruff, the gate, pytest and their children inherit it
    root = Path(__file__).resolve().parents[2]
    python_bin = _resolve_python(root)
    if is_store_python(python_bin):
        print(f"warning: {python_bin} is a Microsoft Store Python: Windows can close all its processes at once, "
              "this check included. A Python from elsewhere avoids it.", file=sys.stderr, flush=True)
    env = dict(os.environ)
    env["PATH"] = str(Path(python_bin).parent) + os.pathsep + env.get("PATH", "")
    commands = [
        ([python_bin, str(root / "03-INFRA/scripts/ruff_baseline_check.py")],
         {**env, "NEXGEN_RUFF_ENTRY_DIR": str(root / "03-INFRA/scripts")}),
        ([python_bin, str(root / "03-INFRA/scripts/discipline.py"), "gate"], env),
        ([python_bin, "-m", "pytest", *sys.argv[1:]], env),
    ]
    for command, command_env in commands:
        result = subprocess.run(command, cwd=root, env=command_env, check=False, **no_window_kwargs())
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
