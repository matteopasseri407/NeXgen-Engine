"""The minimal memory: no server and no Docker, two assistants writing into one Git folder.

The launcher is started the way a CLI starts it (a child process over stdio, with the real
MCP client), once per assistant, and the proof is in `git log`.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import anyio
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from mcp.client.session import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402
from mcp.types import Implementation  # noqa: E402

from nexgen_core.memory import local, serve  # noqa: E402

SERVE = SCRIPTS_DIR / "nexgen_core" / "memory" / "serve.py"


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                          encoding="utf-8", check=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    folder = tmp_path / "vault"
    folder.mkdir()
    (folder / "00-START-HERE.md").write_text("# Start\n", encoding="utf-8")
    _git(folder, "init", "-b", "main")
    _git(folder, "add", ".")
    _git(folder, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-m", "first")
    return folder


def _write_note(vault: Path, assistant: str, note: str) -> None:
    async def go() -> None:
        parameters = StdioServerParameters(command=sys.executable, args=[str(SERVE), "--vault", str(vault)],
                                           env=dict(os.environ))
        async with stdio_client(parameters) as (read, write):
            async with ClientSession(read, write, client_info=Implementation(name=assistant, version="1")) as session:
                await session.initialize()
                result = await session.call_tool("create_note", {"note_path": note, "content": f"# {assistant}\n"})
                assert not result.is_error, result.content

    anyio.run(go)


def test_two_assistants_write_through_the_same_door_and_git_says_who(vault: Path):
    _write_note(vault, "claude-code", "01-NOTES/from-claude.md")
    _write_note(vault, "codex-cli", "01-NOTES/from-codex.md")

    assert (vault / "01-NOTES" / "from-claude.md").is_file() and (vault / "01-NOTES" / "from-codex.md").is_file()
    log = _git(vault, "log", "-2", "--format=%an|%B")
    assert "Agent: claude-code" in log and "Agent: codex-cli" in log
    assert log.count(f"{serve.computer_id()} via NeXgen memory|") == 2
    assert _git(vault, "status", "--porcelain") == ""


def test_a_folder_that_is_not_a_git_repository_says_what_to_run(tmp_path: Path):
    with pytest.raises(SystemExit, match="git -C"):
        serve.git_dir(tmp_path)


def test_connect_replaces_the_server_address_and_disconnect_gives_it_back(tmp_path: Path):
    from nexgen_core.mcp_state import apply_state_overrides, load_mcp_state, save_mcp_state

    save_mcp_state({"servers": {"vault-library": {"enabled": True}}}, tmp_path)
    local.connect(tmp_path)
    manifest = {"vault-library": {"transport": "http", "url": "${VAULT_LIBRARY_URL}", "require_env": "VAULT_LIBRARY_URL"}}
    served = apply_state_overrides(manifest, tmp_path)["vault-library"]
    assert served["transport"] == "stdio" and served["url"] is None and served["require_env"] is None

    local.disconnect(tmp_path)
    assert load_mcp_state(tmp_path)["servers"]["vault-library"] == {"enabled": True}


def test_the_launcher_starts_git_without_a_console_window(tmp_path, monkeypatch):
    seen = {}

    def run(argv, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout=str(tmp_path), stderr="")

    monkeypatch.setattr(serve.subprocess, "run", run)
    monkeypatch.setattr("nexgen_core.processes.no_window_kwargs", lambda: {"creationflags": 7})

    serve.git_dir(tmp_path)

    assert seen["creationflags"] == 7
