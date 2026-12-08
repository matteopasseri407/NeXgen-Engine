"""A write whose commit fails leaves the vault as it found it, so the next write is not refused."""
from __future__ import annotations

import subprocess

import pytest

from test_deploy_vault_mcp_push_race import _git, _served

REFUSAL = "error: insufficient permission for adding an object to repository database"


def _fail(service, monkeypatch, command: str) -> None:
    """Make one git command of the service fail, once, as a refused object folder does."""
    real, left = service._run_git_raw, [1]

    def run(args):
        if args[0] == command and left:
            left.pop()
            return subprocess.CompletedProcess(args, 128, "", REFUSAL)
        return real(args)

    monkeypatch.setattr(service, "_run_git_raw", run)


@pytest.mark.parametrize("command", ["add", "write-tree", "commit-tree"])
def test_a_failed_commit_gives_git_s_error_and_does_not_block_the_next_write(tmp_path, monkeypatch, command):
    service, bare, _other = _served(tmp_path, monkeypatch)
    _fail(service, monkeypatch, command)

    with pytest.raises(RuntimeError, match="insufficient permission"):
        service.append_note("Note.md", "never lands")

    assert (service.root / "Note.md").read_bytes() == b"first\n"
    service.create_note("Other.md", "lands")
    assert _git(f"--git-dir={bare}", "show", "main:Other.md") == "lands\n"
    assert _git(f"--git-dir={bare}", "show", "main:Note.md") == "first\n"


def test_a_failed_commit_of_a_new_note_removes_it(tmp_path, monkeypatch):
    service, bare, _other = _served(tmp_path, monkeypatch)
    _fail(service, monkeypatch, "commit-tree")

    with pytest.raises(RuntimeError, match="insufficient permission"):
        service.create_note("New.md", "never lands")

    assert not (service.root / "New.md").exists()
    assert _git(f"--git-dir={bare}", f"--work-tree={service.root}", "status", "--porcelain") == ""
