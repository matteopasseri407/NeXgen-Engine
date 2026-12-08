"""An update meets a Vault another computer has published to.

The pin is published with `vault push` and one explicit file, which never rebases: with the remote ahead it
committed, refused, and left that commit behind, and so did the rollback. Everything here is a fake Vault with a
bare remote in `tmp_path`; the push is the real publisher, run in-process.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from nexgen_core import git_ops
from test_nexgen_update_command import _env, _git, _load_updater, _tree_entry, _upgrade_fixture

PIN = "99-INDEX/ENGINE-PIN.txt"


def _commit(repo: Path, name: str) -> None:
    (repo / name).write_text(name, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-m", name)


def _vault(tmp_path: Path, head: str) -> tuple[Path, Path]:
    """A Vault with its remote, and the clone of a second computer."""
    remote, data, other = tmp_path / "vault.git", tmp_path / "data", tmp_path / "other"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(remote), str(data)], check=True, capture_output=True)
    for key, value in (("user.name", "t"), ("user.email", "t@t"), ("commit.gpgsign", "false")):
        _git(data, "config", key, value)  # the publisher commits with the clone's own identity
    (data / "99-INDEX").mkdir()
    (data / PIN).write_text(f"{head}\n", encoding="utf-8")
    _git(data, "add", PIN)
    _git(data, "commit", "-m", "seed engine pin")
    _git(data, "push", "origin", "HEAD:main")
    subprocess.run(["git", "clone", str(remote), str(other)], check=True, capture_output=True)
    return data, other


def _run_with_the_real_publisher(updater, monkeypatch, engine: Path, data: Path) -> None:
    entry, real_run = _tree_entry(engine), updater._run

    def run(args, **kwargs):
        if args[: len(entry) + 2] == [*entry, "vault", "push"]:
            message, files = args[len(entry) + 3], args[len(entry) + 5:]
            done, said = git_ops.publish_changes(data, "main", "origin", commit_msg=message, files_to_commit=files)
            return subprocess.CompletedProcess(args, 0 if done else 1, f"{said}\n", "")
        if args == [*entry, "apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", run)
    monkeypatch.setattr(updater, "_doctor", lambda *a, **k: (0, 0))


def _ahead_of_remote(data: Path) -> str:
    _git(data, "fetch", "origin")
    return _git(data, "log", "--format=%s", "origin/main..HEAD").stdout.strip()


@pytest.fixture
def installed(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    head = _git(engine, "rev-parse", "HEAD").stdout.strip()
    data, other = _vault(tmp_path, head)
    _run_with_the_real_publisher(updater, monkeypatch, engine, data)
    return updater, engine, data, other, head


def _update(updater, engine: Path, data: Path) -> int:
    return updater.main(["--yes", "--allow-unverified"], environ=_env(engine, data))


def test_a_vault_that_is_behind_is_aligned_before_the_pin_is_published(installed):
    updater, engine, data, other, _head = installed
    _commit(other, "note-from-the-other-computer.md")
    _git(other, "push", "origin", "main")

    assert _update(updater, engine, data) == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (data / "note-from-the-other-computer.md").is_file()
    assert _ahead_of_remote(data) == ""


def test_a_vault_that_diverged_stops_the_update_before_the_engine_moves(installed, capsys):
    updater, engine, data, other, _head = installed
    _commit(other, "theirs.md")
    _git(other, "push", "origin", "main")
    _commit(data, "mine.md")

    assert _update(updater, engine, data) == 1
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    said = capsys.readouterr()
    assert "nexgen vault push" in said.err and "Nothing was installed" in said.err
    assert "Rolled back" not in said.err
    assert _ahead_of_remote(data) == "mine.md"


def test_a_refused_pin_says_why_and_leaves_no_commit_behind(installed, tmp_path, capsys):
    updater, engine, data, _other, head = installed
    _git(data, "remote", "set-url", "--push", "origin", str(tmp_path / "nowhere.git"))

    assert _update(updater, engine, data) == 1
    error = capsys.readouterr().err
    assert "nowhere.git" in error  # git's own reason, not only "could not publish"
    assert "the engine pin was not restored" not in error
    assert _ahead_of_remote(data) == ""
    assert (data / PIN).read_text(encoding="utf-8").strip() == head
    assert _git(data, "status", "--porcelain").stdout == ""
