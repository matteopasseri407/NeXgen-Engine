"""The server's git commands never open a window.

A computer that keeps its notes locally runs the server as a background process; on Windows each child
without this flag opens a console window on the person's screen.
"""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server import vault_git  # noqa: E402


def test_git_is_started_without_a_window(tmp_path, monkeypatch):
    asked: dict = {}

    def run(args, **options):
        asked.update(options)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(vault_git, "subprocess", types.SimpleNamespace(run=run, CREATE_NO_WINDOW=0x08000000, DEVNULL=subprocess.DEVNULL))
    service = types.SimpleNamespace(
        root=tmp_path,
        _settings=types.SimpleNamespace(git_dir=tmp_path, git_author_name="n", git_author_email="e@example.com"),
        _policy=types.SimpleNamespace(commit_identity=lambda _name: ("n", "")),
    )

    vault_git.GitMixin._run_git_raw(service, ["status"])

    assert asked["creationflags"] == 0x08000000
    assert asked["stdin"] == subprocess.DEVNULL
