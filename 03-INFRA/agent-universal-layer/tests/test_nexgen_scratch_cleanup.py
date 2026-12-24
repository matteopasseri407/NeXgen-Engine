"""The folders the guardian, `skill add` and `update --show` clone into are gone when they end.

Git writes its objects read-only, which on Windows a plain delete leaves behind.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import pytest

from nexgen_core import skill_add_judge, thirdparty_guard, thirdparty_show
from nexgen_core.processes import no_window_kwargs


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                          capture_output=True, text=True, check=True, **no_window_kwargs())
    return done.stdout.strip()


@pytest.fixture
def source(tmp_path, monkeypatch):
    repo = tmp_path / "source"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "SKILL.md").write_text("one\n", encoding="utf-8")
    _git(repo, "add", "SKILL.md")
    _git(repo, "commit", "-q", "-m", "one")
    first = _git(repo, "rev-parse", "HEAD")
    (repo / "SKILL.md").write_text("two\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "two")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    monkeypatch.setattr(thirdparty_guard, "_resolve_clone_target", lambda r: r)
    return str(repo), first, _git(repo, "rev-parse", "HEAD"), scratch


def test_the_guardian_leaves_no_folder_also_when_it_fails(source):
    repo, first, head, scratch = source

    thirdparty_guard.judge_github_skill("skill 'demo'", repo, first, head)
    thirdparty_guard.judge_github_skill("skill 'demo'", repo, "0" * 40, head)

    assert list(scratch.iterdir()) == []


def test_skill_add_leaves_no_folder_also_when_it_fails(source):
    repo, _first, head, scratch = source

    skill_add_judge.judge_new_skill("skill 'demo'", repo, head)
    skill_add_judge.judge_new_skill("skill 'demo'", repo, "0" * 40)

    assert list(scratch.iterdir()) == []


def test_show_leaves_no_folder(source):
    repo, first, head, scratch = source

    thirdparty_show._git_details({"repo": repo, "scope": "."}, first, head)

    assert list(scratch.iterdir()) == []
