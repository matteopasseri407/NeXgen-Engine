"""Going back must not leave in the Vault a pin commit the remote never got, and one left earlier must not block.

A push cut short (a time limit, Ctrl-C) leaves the commit it was sending; updaters before this one also left the
restored pin behind. Such a commit made the next update refuse a Vault that had "diverged" by itself. Fake engine,
fake Vault and bare remote under `tmp_path`.
"""
from __future__ import annotations

from test_nexgen_update_command import _git
from test_nexgen_update_vault_behind import PIN, _ahead_of_remote, _commit, _update, installed  # noqa: F401 - fixture


def _local_pin_commit(data, value: str) -> None:
    (data / PIN).write_bytes(f"{value}\n".encode())
    _git(data, "commit", "-m", "Pin NeXgen Engine to v0.1.0", "--", PIN)


def test_a_push_cut_short_leaves_no_pin_commit_after_going_back(installed, monkeypatch, tmp_path, capsys):  # noqa: F811
    updater, engine, data, _other, head = installed
    publisher = updater._run

    def cut_short(args, **kwargs):
        if "vault" in args and "push" in args:
            _git(data, "remote", "set-url", "--push", "origin", str(tmp_path / "nowhere.git"))
            if _git(data, "log", "--format=%s", "-1").stdout.startswith("seed"):
                _git(data, "commit", "-m", args[args.index("-m") + 1], "--", PIN)
                raise updater.StepTimeout("update command timeout", waited=1.0)
        return publisher(args, **kwargs)

    monkeypatch.setattr(updater, "_run", cut_short)

    assert _update(updater, engine, data) == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == head
    assert _ahead_of_remote(data) == "", capsys.readouterr().err
    assert (data / PIN).read_text(encoding="utf-8").strip() == head
    assert _git(data, "status", "--porcelain").stdout == ""


def test_a_pin_commit_left_by_an_earlier_attempt_does_not_block_the_update(installed, capsys):  # noqa: F811
    updater, engine, data, other, head = installed
    _local_pin_commit(data, "d" * 40)
    _commit(other, "a-note.md")
    _git(other, "push", "origin", "main")

    assert _update(updater, engine, data) == 0, capsys.readouterr().err
    assert (data / "a-note.md").is_file()
    assert _ahead_of_remote(data) == ""


def test_a_commit_of_the_person_is_never_taken_away(installed):  # noqa: F811
    updater, engine, data, other, _head = installed
    _local_pin_commit(data, "d" * 40)
    _commit(data, "mine.md")
    _commit(other, "theirs.md")
    _git(other, "push", "origin", "main")

    assert _update(updater, engine, data) == 1
    assert _ahead_of_remote(data).splitlines() == ["mine.md", "Pin NeXgen Engine to v0.1.0"]
