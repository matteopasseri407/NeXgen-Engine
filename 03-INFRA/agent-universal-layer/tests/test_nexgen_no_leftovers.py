"""A run of the battery leaves behind only its last failed run.

Runs real nested pytest sessions with the repository's own `pyproject.toml`, so that a change to the retention
settings or to the temporary-folder guard turns this red.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import conftest
import pytest

from nexgen_core.processes import no_window_kwargs

PYPROJECT = Path(__file__).resolve().parents[3] / "pyproject.toml"


def _run(folder: Path, root: Path, body: str) -> int:
    """One pytest session over one test file, configured as the repository is."""
    folder.mkdir(exist_ok=True)
    shutil.copy2(PYPROJECT, folder / "pyproject.toml")
    (folder / "test_it.py").write_text(body, encoding="utf-8")
    env = {**os.environ, "PYTEST_DEBUG_TEMPROOT": str(root), "PYTEST_ADDOPTS": ""}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-c", "pyproject.toml", "-p", "no:cacheprovider",
                           "test_it.py"], cwd=folder, env=env, capture_output=True, timeout=120,
                          **no_window_kwargs()).returncode


def _kept(root: Path) -> list[str]:
    """The test folders still on disk, one name per folder."""
    return sorted(entry.name for run in root.glob("pytest-of-*/pytest-*") if not run.is_symlink()
                  for entry in run.iterdir() if entry.is_dir() and not entry.is_symlink())


def test_only_the_last_failed_run_stays(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    passing = "def test_passes(tmp_path):\n    (tmp_path / 'x').write_text('x')\n"

    assert _run(tmp_path / "p", root, passing) == 0
    assert _kept(root) == []
    assert _run(tmp_path / "a", root, "def test_first(tmp_path):\n    assert False\n") == 1
    assert _run(tmp_path / "b", root, "def test_second(tmp_path):\n    assert False\n") == 1
    assert _run(tmp_path / "p", root, passing) == 0

    assert _kept(root) == ["test_second0"]


def test_a_killed_run_is_unlocked_so_it_can_go(tmp_path):
    for name, pid in (("pytest-0", 2**31 - 2), ("pytest-1", os.getpid())):
        (tmp_path / name).mkdir()
        (tmp_path / name / ".lock").write_text(str(pid))

    conftest.forget_dead_runs(tmp_path)

    assert not (tmp_path / "pytest-0" / ".lock").exists() and (tmp_path / "pytest-1" / ".lock").exists()


@pytest.mark.parametrize("leave, code", [("", 0), ("tempfile.mkdtemp()", 1)])
def test_a_folder_left_in_temp_turns_the_run_red(tmp_path, leave, code):
    guard = (f"import sys\nsys.path.insert(0, {str(Path(conftest.__file__).parent)!r})\n"
             "import tempfile\nfrom conftest import nothing_left_in_temp\n"
             f"def test_one():\n    {leave or 'pass'}\n")
    (tmp_path / "root").mkdir()

    assert _run(tmp_path / "run", tmp_path / "root", guard) == code
