"""The release verifier runs alone from a copy, and still opens no window."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import release_trust  # noqa: E402


def test_a_copy_of_the_verifier_starts_with_nothing_beside_it(tmp_path):
    copy = tmp_path / "release_trust.py"
    shutil.copyfile(SCRIPTS_DIR / "nexgen_core" / "release_trust.py", copy)
    done = subprocess.run([sys.executable, "-I", str(copy), "--help"], cwd=tmp_path,
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr


def test_without_a_console_its_children_get_no_window(monkeypatch):
    monkeypatch.setattr(release_trust, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(release_trust, "ctypes", SimpleNamespace())
    assert release_trust._no_window_kwargs() == {"creationflags": 0x08000000}
