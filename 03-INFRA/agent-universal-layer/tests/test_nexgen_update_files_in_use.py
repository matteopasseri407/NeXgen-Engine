"""A file that a running program holds open does not fail the update at the first try.

On Windows a program that has a file open (an agent CLI, an MCP server started from the engine's tree, the
antivirus for a moment) makes git refuse to replace it: `error: unable to unlink old 'CHANGELOG.md': Invalid
argument`, the exact text a real held file produced there. The update waits and tries again; if the file stays
held it goes back to the previous version with the tree clean, instead of leaving half of the files new.
The refusal is simulated, so the behavior is the same on every system the suite runs on.
"""
from __future__ import annotations

import importlib.util
import subprocess

from conftest import REAL_VAULT
from test_nexgen_update_command import _env, _git, _upgrade_fixture

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"
REFUSAL = "error: unable to unlink old 'CHANGELOG.md': Invalid argument\n"


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_in_use", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _a_program_holds_the_file(updater, engine, monkeypatch, *, refusals: int | None) -> list[int]:
    """git's merge fails `refusals` times (None: always), each time after replacing one file, as a real checkout does."""
    real_git = updater._git
    attempts: list[int] = []

    def git(repo, *args, **kwargs):
        if args[:1] == ("merge",) and args[1:2] != ("--abort",):
            attempts.append(1)
            if refusals is None or len(attempts) <= refusals:
                arriving = real_git(repo, "cat-file", "blob", f"{args[-1]}:CHANGELOG.md").stdout
                (engine / "CHANGELOG.md").write_text(arriving[: len(arriving) // 2], encoding="utf-8")
                return subprocess.CompletedProcess(args, 1, "", REFUSAL)
        return real_git(repo, *args, **kwargs)

    monkeypatch.setattr(updater, "REFUSES_OPEN_FILES", True)
    monkeypatch.setattr(updater, "MERGE_RETRY_SECONDS", (0.0, 0.0, 0.0))
    monkeypatch.setattr(updater, "_git", git)
    return attempts


def test_a_file_held_for_a_few_seconds_is_waited_for(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    attempts = _a_program_holds_the_file(updater, engine, monkeypatch, refusals=2)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert len(attempts) == 3, "the merge was not tried again after each refusal"
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"


def test_a_file_that_stays_held_leaves_the_old_version_with_a_clean_tree(tmp_path, monkeypatch, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    attempts = _a_program_holds_the_file(updater, engine, monkeypatch, refusals=None)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert len(attempts) == 4, "one try and one more after each wait"
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert _git(engine, "status", "--porcelain").stdout == "", "half of the files were left new"
    error = capsys.readouterr().err
    assert "still at" in error
