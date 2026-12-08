"""The leak scan CI runs, run on the commits a push is about to publish.

One job: for a repository that ships the scanner, hand it every unpublished commit, merges
included, with the rules and the published baseline CI uses. CI scans each commit, not the
final tree, so a value removed by a later commit is refused here too. `discipline ci` does
not call this: that job has no gitleaks, and CI scans in a step of its own.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from nexgen_core.processes import no_window_kwargs

from .gitutil import unpublished
from .violations import Violation

SCAN_DIR = "03-INFRA/agent-universal-layer/leak-scan"


def check_leaks(root: Path, base: str, head: str) -> list[Violation]:
    """One violation per unpublished commit the scanner refuses; none where there is no scanner."""
    scanner, rules = root / SCAN_DIR / "leak_scan.py", root / SCAN_DIR / "gitleaks.toml"
    if not scanner.is_file():
        return []
    found: list[Violation] = []
    for commit in unpublished(root, base, head):
        done = subprocess.run(
            [sys.executable, str(scanner), "--config", str(rules), "--repo", str(root),
             "--commit-range", f"{commit}^!"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=900,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **no_window_kwargs())
        if not done.returncode:
            continue
        said = (done.stdout + done.stderr).strip()
        found.append(Violation(f"commit {commit[:8]}", f"the leak scan refuses it, as CI would:\n{said}", "leak"))
        if "BLOCKING" not in done.stdout:  # the scan could not run: every other commit would say the same
            break
    return found
