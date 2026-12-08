"""`nexgen update` has to succeed at the first attempt on a computer whose Vault is behind.

Every computer publishes the same engine pin. A computer that updates after the others found the pin it was about to
publish already on the remote: replaying its own commit then produced nothing, git called that an error, the update
went back, and the next attempt, on the state the first one left, succeeded. Every updater already installed
publishes the pin with the `vault push` of the tree it has just installed, so the publisher is where this is fixed.
Everything is a fake engine and a fake Vault with a bare remote under `tmp_path`.
"""
from __future__ import annotations

import pytest

from nexgen_core import git_ops
from test_nexgen_update_command import _git
from test_nexgen_update_vault_behind import PIN, _ahead_of_remote, _commit, _update, installed  # noqa: F401 - fixture


def _publish_pin(repo, value: str) -> None:
    """Another computer publishes its pin, byte for byte as a Linux machine writes it."""
    (repo / PIN).write_bytes(f"{value}\n".encode())
    _git(repo, "add", PIN)
    _git(repo, "commit", "-m", f"Pin NeXgen Engine to {value[:9]}")
    _git(repo, "push", "origin", "main")


def _remote_pin(data) -> str:
    _git(data, "fetch", "origin")
    return _git(data, "show", f"origin/main:{PIN}").stdout


@pytest.mark.parametrize("already_there", ["the same release", "a release in between"])
def test_the_pin_step_of_an_installed_updater_publishes_over_a_vault_that_is_behind(installed, already_there):  # noqa: F811
    _updater, _engine, data, other, head = installed
    _publish_pin(other, "b" * 40 if already_there == "the same release" else "c" * 40)
    _commit(other, "a-note-from-another-computer.md")
    _git(other, "push", "origin", "main")

    # What an updater up to 4.0.0 does: write the pin on the Vault it never aligned, then `vault push` that one file.
    (data / PIN).write_bytes(f"{'b' * 40}\n".encode())
    done, said = git_ops.publish_changes(data, "main", "origin", commit_msg="Pin NeXgen Engine to v0.2.0", files_to_commit=[PIN])

    assert done, said
    assert _remote_pin(data).strip() == "b" * 40
    assert (data / "a-note-from-another-computer.md").is_file()
    assert _ahead_of_remote(data) == ""
    assert _git(data, "status", "--porcelain").stdout == ""
    assert head != "b" * 40


def test_the_same_pin_arriving_during_the_update_does_not_send_it_back(installed, monkeypatch, capsys):  # noqa: F811
    updater, engine, data, other, _head = installed
    publisher = updater._run

    def another_computer_gets_there_first(args, **kwargs):
        if "push" in args and "vault" in args and _git(other, "log", "--format=%s", "-1").stdout.startswith("seed"):
            target = _git(engine, "rev-parse", "HEAD").stdout.strip()
            _publish_pin(other, target)
        return publisher(args, **kwargs)

    monkeypatch.setattr(updater, "_run", another_computer_gets_there_first)

    assert _update(updater, engine, data) == 0, capsys.readouterr().err
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert _remote_pin(data).strip() == _git(engine, "rev-parse", "HEAD").stdout.strip()
    assert _ahead_of_remote(data) == ""


def test_the_pin_is_written_with_the_same_bytes_on_every_computer(installed):  # noqa: F811
    updater, engine, data, _other, _head = installed

    assert _update(updater, engine, data) == 0
    assert (data / PIN).read_bytes() == f"{_git(engine, 'rev-parse', 'HEAD').stdout.strip()}\n".encode()


def test_a_note_changed_identically_on_both_sides_is_published_not_a_conflict(installed):  # noqa: F811
    _updater, _engine, data, other, _head = installed
    _commit(other, "same.md")
    _git(other, "push", "origin", "main")
    (data / "same.md").write_text("same.md", encoding="utf-8")

    done, said = git_ops.publish_changes(data, "main", "origin", commit_msg="the same note", files_to_commit=["same.md"])

    assert done, said
    assert _ahead_of_remote(data) == ""
