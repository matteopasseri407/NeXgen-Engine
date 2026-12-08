"""A push into the served repository cannot be undone by a note write that was already running.

The checkout hook of a push now waits on the server's write lock, and the write moves the branch only from
the commit it checked, so a branch that moved in between is a refusal and not a silent overwrite.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp"
if str(DEPLOY / "src") not in sys.path:
    sys.path.insert(0, str(DEPLOY / "src"))

from vault_mcp_server.config import Settings  # noqa: E402
from vault_mcp_server.vault import VaultService  # noqa: E402


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def _identity(repo: Path) -> None:
    _git("-C", str(repo), "config", "user.email", "t@example.com")
    _git("-C", str(repo), "config", "user.name", "t")
    _git("-C", str(repo), "config", "core.autocrlf", "false")


def _served(tmp_path: Path, monkeypatch) -> tuple[VaultService, Path, Path]:
    """A bare repository with a checked-out worktree, as the server has it, and a second clone."""
    bare, worktree, other = tmp_path / "vault.git", tmp_path / "worktree", tmp_path / "other"
    _git("init", "-q", "--bare", "--initial-branch=main", str(bare))
    _git("clone", "-q", str(bare), str(other))
    _identity(other)
    (other / "Note.md").write_bytes(b"first\n")
    _git("-C", str(other), "add", "-A")
    _git("-C", str(other), "commit", "-q", "-m", "seed")
    _git("-C", str(other), "push", "-q", "origin", "HEAD:main")
    worktree.mkdir()
    _identity(bare)
    _git(f"--git-dir={bare}", f"--work-tree={worktree}", "checkout", "-q", "-f", "main")
    monkeypatch.delenv("VAULT_MCP_CLIENTS_FILE", raising=False)
    monkeypatch.setenv("VAULT_ROOT", str(worktree))
    monkeypatch.setenv("VAULT_GIT_DIR", str(bare))
    monkeypatch.setenv("VAULT_WRITE_ENABLED", "true")
    monkeypatch.setenv("VAULT_TOKEN", "made-up-token")
    return VaultService(Settings.from_env()), bare, other


def test_a_push_that_moves_the_branch_during_a_write_refuses_the_write(tmp_path, monkeypatch):
    service, bare, other = _served(tmp_path, monkeypatch)
    write = service._write_note_file

    def push_then_write(*args, **kwargs):
        (other / "Note.md").write_bytes(b"first\npushed from elsewhere\n")
        _git("-C", str(other), "commit", "-q", "-am", "pushed")
        _git("-C", str(other), "push", "-q", "origin", "HEAD:main")
        write(*args, **kwargs)

    monkeypatch.setattr(service, "_write_note_file", push_then_write)

    with pytest.raises(RuntimeError, match="read_note and retry"):
        service.append_note("Note.md", "from the server")

    assert _git(f"--git-dir={bare}", "show", "main:Note.md") == "first\npushed from elsewhere\n"
    assert _git(f"--git-dir={bare}", "log", "--format=%s", "main").split("\n")[0] == "pushed"


def test_the_first_note_of_an_empty_repository_is_committed(tmp_path, monkeypatch):
    service, bare, _other = _served(tmp_path, monkeypatch)
    _git(f"--git-dir={bare}", "update-ref", "-d", "refs/heads/main")
    (bare / "index").unlink()
    (service.root / "Note.md").unlink()

    service.create_note("New.md", "hello")

    assert _git(f"--git-dir={bare}", "log", "--format=%s", "main") == "vault: create New.md\n"


def test_the_hook_waits_on_the_lock_the_server_holds(tmp_path, monkeypatch):
    service, bare, _other = _served(tmp_path, monkeypatch)

    service.append_note("Note.md", "x")

    assert (bare / "nexgen-write.lock").is_file()
    script = (DEPLOY / "provision-vault-repo.sh").read_text(encoding="utf-8")
    assert 'flock "$BARE_DIR/nexgen-write.lock" git checkout -f "$BRANCH"' in script
