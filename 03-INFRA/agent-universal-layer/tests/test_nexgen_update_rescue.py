"""An update cut off while git rewrites the program itself: the command still starts, and repairs the folder.

The launcher, the program and git are the real ones. The folder is left as a killed git leaves it: some files new,
some gone, one empty. Without the copy beside it the command said nothing at all, or stopped on a missing name.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from nexgen_core import shims, updater_lock, updater_rescue
from nexgen_core.paths import resolve_state_dir
from test_nexgen_update_command import _env, _load_updater, _upgrade_fixture
from test_nexgen_update_keeps_work import _fail, _run as _update

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
ENTRY = "03-INFRA/scripts/nexgen_core/cli/__init__.py"
PARTNER = "03-INFRA/scripts/nexgen_core/cli/conventions.py"
HIDDEN = {"creationflags": 0x08000000} if os.name == "nt" else {}


def _git(repo: Path, *args: str) -> str:
    named = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
    done = subprocess.run(["git", "-C", str(repo), *named, *args], capture_output=True, text=True, encoding="utf-8", timeout=60, check=False, **HIDDEN)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def cut(tmp_path, monkeypatch):
    """A home whose engine was going from one version to the next: (home, engine, state, launcher)."""
    home = tmp_path / "casa mia"
    engine = home / "KnowledgeVault"
    for package in ("nexgen_core", "nexgen_local"):
        shutil.copytree(SCRIPTS / package, engine / "03-INFRA/scripts" / package, ignore=shutil.ignore_patterns("__pycache__"))
    (engine / "VERSION").write_bytes(b"0.1.0\n")
    (engine / ".gitignore").write_bytes(b"__pycache__/\n")
    _git(home, "init", "-q", "-b", "main", str(engine))
    _git(engine, "add", "-A")
    _git(engine, "commit", "-qm", "old")
    old = _git(engine, "rev-parse", "HEAD")
    for name in (ENTRY, PARTNER, "VERSION"):
        (engine / name).write_bytes((engine / name).read_bytes() + b"\n")
    _git(engine, "commit", "-qam", "new")
    new = _git(engine, "rev-parse", "HEAD")
    _git(engine, "reset", "-q", "--hard", old)
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    for name in ("AGENT_STATE_DIR", "XDG_STATE_HOME", "NEXGEN_HOME", "AGENT_ENGINE_ROOT", "NEXGEN_DURING_UPDATE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEXGEN_LANG", "en")
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    state = resolve_state_dir(home)
    state.mkdir(parents=True, exist_ok=True)
    updater_lock.write_journal(state, step="merge", previous_head=old, target_rev=new, target_label="v0.2.0", moving_from=old, moving_to=new)
    launchers = shims.install_shims(scripts_dir=engine / "03-INFRA/scripts", bin_dir=home / ".local/bin", home=home)
    note = engine / "01-NOTES/riunione di lunedì.md"
    note.parent.mkdir()
    note.write_bytes("però\r\n".encode())
    return home, engine, state, next(Path(item) for item in launchers if Path(item).stem == "nexgen")


def _run(launcher: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(launcher), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=120, check=False, **HIDDEN)


def _damage(engine: Path, how: str) -> None:
    if how == "the entry is empty":
        (engine / ENTRY).write_bytes(b"")
    elif how == "the entry is gone":
        (engine / ENTRY).unlink()
    else:
        (engine / PARTNER).unlink()
    (engine / "VERSION").write_bytes(b"0.1.0\n\n")  # this one had already arrived


@pytest.mark.parametrize("how", ["the entry is empty", "the entry is gone", "a module is gone"])
def test_the_command_repairs_a_program_cut_in_half_and_then_runs(cut, how):
    _home, engine, state, launcher = cut
    updater_rescue.leave(state)
    _damage(engine, how)
    (engine / ".git/index.lock").write_bytes(b"")  # and git never let go of its lock

    ran = _run(launcher, "--version")

    assert ran.returncode == 0, ran.stderr
    assert "nexgen" in ran.stdout.lower()
    assert _git(engine, "status", "--porcelain", "--untracked-files=no") == ""
    assert (engine / "01-NOTES/riunione di lunedì.md").read_bytes() == "però\r\n".encode()
    assert not updater_rescue.script(state).exists()
    assert updater_lock.read_journal(state)["target_label"] == "v0.2.0"  # the update itself is still owed, and named


def test_a_file_the_power_cut_emptied_after_git_had_finished_comes_back(cut):
    """git moves the branch before the disk has every file: the last ones can come back empty."""
    _home, engine, state, launcher = cut
    updater_rescue.leave(state)
    _git(engine, "merge", "-q", "--ff-only", updater_lock.read_journal(state)["moving_to"])
    (engine / ENTRY).write_bytes(b"")

    ran = _run(launcher, "--version")

    assert ran.returncode == 0, ran.stderr
    assert "nexgen" in ran.stdout.lower()
    assert (engine / "VERSION").read_bytes() == b"0.1.0\n\n"  # the new version, whole
    assert _git(engine, "status", "--porcelain", "--untracked-files=no") == ""


def test_a_repair_that_fails_says_so_and_ends(cut):
    _home, engine, state, launcher = cut
    updater_rescue.leave(state)
    _damage(engine, "the entry is empty")
    (engine / ".git/HEAD").write_bytes(b"not a branch\n")

    ran = _run(launcher, "doctor")

    assert ran.returncode == 1
    assert "Your notes are safe" in ran.stderr and "run the same command again" in ran.stderr
    assert "Traceback" not in ran.stderr
    assert updater_rescue.script(state).exists()  # the next try finds it


def test_a_copy_that_was_not_finished_is_ignored(cut):
    _home, _engine, state, launcher = cut
    half = state / f"{updater_rescue.FOLDER}.part"
    half.mkdir()
    (half / updater_rescue.ARCHIVE).write_bytes(b"PK half")

    ran = _run(launcher, "--version")

    assert ran.returncode == 0, ran.stderr
    assert "nexgen" in ran.stdout.lower()


def test_the_copy_holds_the_program_and_nothing_else(tmp_path):
    updater_rescue.leave(tmp_path)

    folder = tmp_path / updater_rescue.FOLDER
    with zipfile.ZipFile(folder / updater_rescue.ARCHIVE) as copy:
        names = copy.namelist()

    assert "nexgen_core/updater_tree.py" in names
    assert all(name.endswith(".py") and name.startswith("nexgen_core/") for name in names)
    assert {path.name for path in folder.iterdir()} == {"__main__.py", updater_rescue.ARCHIVE}
    assert [path.name for path in tmp_path.iterdir()] == [updater_rescue.FOLDER]
    updater_rescue.forget(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_an_update_in_progress_is_waited_for_not_repaired(cut, monkeypatch):
    """The command typed while another window is updating must not touch the folder under that update."""
    _home, engine, state, _launcher = cut
    updater_rescue.leave(state)
    _damage(engine, "the entry is empty")
    monkeypatch.setattr(updater_rescue, "WAIT_SECONDS", 0.5)

    with updater_lock.exclusive(state):
        with pytest.raises(updater_lock.AlreadyRunning):
            updater_rescue.repair(engine, state)

    assert (engine / ENTRY).read_bytes() == b""
    assert updater_rescue.script(state).exists()


@pytest.mark.parametrize("end", ["well", "refused by git", "back to the old version"])
def test_the_spare_program_is_there_only_while_the_folder_moves(tmp_path, monkeypatch, end):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    state = Path(_env(engine)["AGENT_STATE_DIR"])
    real, seen = updater._git, []

    def git(repo, *args, **kwargs):
        if args[0] == "merge" and "--ff-only" in args or args[:2] == ("reset", "--keep"):
            seen.append(updater_rescue.script(state).exists())
            if end == "refused by git":
                return subprocess.CompletedProcess(args, 1, "", "synthetic refusal")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(updater, "_git", git)
    if end == "back to the old version":
        _fail(updater, monkeypatch, "apply")

    assert (_update(updater, engine) == 0) is (end == "well")

    assert seen and all(seen)
    assert not updater_rescue.script(state).exists()
