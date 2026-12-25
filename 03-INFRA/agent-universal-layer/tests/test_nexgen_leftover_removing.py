"""The `.removing` folder a cut removal leaves behind goes at the guard's next round, and only that one.

`nexgen uninstall` renames the engine's environment before deleting it. Cut there, then installed again, the
renamed folder stayed for good.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import folder_users, runtime, scheduler  # noqa: E402
from nexgen_core.guard import GuardRunner  # noqa: E402


@pytest.fixture
def round_of(tmp_path, monkeypatch):
    """A home with an installed environment; returns it and the guard's runtime phase, with no download."""
    for name in ("NEXGEN_RUNTIME_DIR", "XDG_DATA_HOME", "NEXGEN_HOME"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    (home / ".local" / "share" / "nexgen-engine" / "runtime").mkdir(parents=True)
    monkeypatch.setattr(scheduler, "host_mutations_disabled", lambda: False)
    monkeypatch.setattr(runtime, "ensure_runtime", lambda *a, **k: runtime.RuntimeResult(False, ""))
    monkeypatch.setattr(folder_users, "running", list)
    engine = tmp_path / "clone" / "03-INFRA"
    engine.mkdir(parents=True)
    (engine.parent / "pyproject.toml").write_text("", encoding="utf-8")

    def run() -> list[str]:
        actions: list[str] = []
        GuardRunner(vault_data=tmp_path / "vault", engine_root=engine, home=home)._phase_runtime(actions)
        return actions

    return home / ".local" / "share", run


def _leftover(share: Path) -> Path:
    aside = share / "nexgen-engine.removing"
    (aside / "runtime" / "lib").mkdir(parents=True)
    (aside / "runtime" / "lib" / "one.py").write_text("x", encoding="utf-8")
    return aside


def test_the_next_round_removes_what_a_cut_removal_left(round_of):
    share, run = round_of
    aside = _leftover(share)
    said = run()
    assert not aside.exists()
    assert any(str(aside) in line for line in said)
    assert (share / "nexgen-engine" / "runtime").is_dir()


def test_a_folder_holding_something_else_stays(round_of):
    share, run = round_of
    aside = _leftover(share)
    (aside / "mine.txt").write_text("mine", encoding="utf-8")
    run()
    assert (aside / "mine.txt").is_file() and (aside / "runtime" / "lib" / "one.py").is_file()


@pytest.mark.parametrize("answer", ["in use", "unreadable"])
def test_a_folder_that_may_be_in_use_stays(round_of, monkeypatch, answer):
    share, run = round_of
    aside = _leftover(share)

    def running():
        if answer == "unreadable":
            raise folder_users.Unreadable("no list")
        return [folder_users.Process(1, "python", (str(aside / "runtime" / "python"),))]

    monkeypatch.setattr(folder_users, "running", running)
    run()
    assert (aside / "runtime" / "lib" / "one.py").is_file()


def test_the_only_sign_of_a_removal_still_to_finish_stays(round_of):
    share, run = round_of
    aside = _leftover(share)
    (share / "nexgen-engine" / "runtime").rmdir()
    (share / "nexgen-engine").rmdir()
    run()
    assert aside.is_dir()


def test_a_folder_of_another_name_is_not_the_engines(round_of, tmp_path, monkeypatch):
    _, run = round_of
    theirs = tmp_path / "theirs"
    (theirs / "env").mkdir(parents=True)
    other = tmp_path / "theirs.removing"
    (other / "runtime").mkdir(parents=True)
    monkeypatch.setenv("NEXGEN_RUNTIME_DIR", str(theirs / "env"))
    run()
    assert other.is_dir()
