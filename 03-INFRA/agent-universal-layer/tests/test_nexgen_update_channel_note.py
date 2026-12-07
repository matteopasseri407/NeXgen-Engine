"""A tree on a branch says so, instead of looking up to date and never moving again.

`nexgen update` on a checkout of `developer` printed "already at the requested
released version", because the version matched the newest release. The machine
looked updated and would have stayed on that branch forever without a word: the
next question, months later, would have been "why is this server not updating?".
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, updater  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.update_notes import say_if_tree_off_release, tree_off_release  # noqa: E402 - sys.path shim for cloned checkout


def _target() -> SimpleNamespace:
    return SimpleNamespace(release=True, version="2.21.2", ref="v2.21.2", label="v2.21.2", rev="v2.21.2")


def _fake_git(head: str, released: str):
    def fake(repo, *args, check=True):
        if args and args[0] == "merge-base":  # these trees do not hold the release
            return SimpleNamespace(stdout="", returncode=1)
        if args and args[-1] == "HEAD":
            return SimpleNamespace(stdout=head + "\n", returncode=0)
        return SimpleNamespace(stdout=released + "\n", returncode=0)

    return fake


def test_a_tree_off_the_release_names_the_commit_and_the_way_out():
    note = tree_off_release("a" * 40, "b" * 40, "v2.21.2")

    assert note is not None
    assert "aaaaaaaa" in note
    assert "not on v2.21.2" in note
    assert "--channel nightly" in note


def test_a_tree_on_the_release_says_nothing():
    assert tree_off_release("c" * 40, "c" * 40, "v2.21.2") is None


def test_the_update_prints_that_note_and_still_settles(monkeypatch, capsys):
    i18n.set_language("en")
    monkeypatch.setattr(updater, "_git", _fake_git("a" * 40, "b" * 40))

    assert updater._settled(Path("/repo"), "2.21.2", _target(), requested=None) is True

    printed = capsys.readouterr().out
    assert "already at the requested released version" in printed
    assert "not on v2.21.2" in printed


def test_own_commits_on_top_of_the_release_are_not_a_branch(tmp_path, capsys):
    """The person who keeps commits of their own has HEAD above the tag: the release is installed."""
    def git(repo, *args, check=True):
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
            capture_output=True, text=True, check=check, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "release")
    git(tmp_path, "tag", "v2.21.2")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "a note of mine")

    say_if_tree_off_release(tmp_path, "v2.21.2", git)

    assert capsys.readouterr().out == ""
    git(tmp_path, "checkout", "-q", "--orphan", "elsewhere")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "unrelated")
    say_if_tree_off_release(tmp_path, "v2.21.2", git)
    assert "not on v2.21.2" in capsys.readouterr().out
