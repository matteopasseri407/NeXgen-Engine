"""One token per computer on a space instance: read or read-write, a true author, the old token still good.

Everything goes through the real application over HTTP, so what a commit says about its writer is what a
request carrying that token really produces. Every key here is made up.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server.clients import fingerprint  # noqa: E402

CLIENTS = [
    {"id": "office-1", "key_sha256": fingerprint("made-up-one"), "read": ["*"], "write": ["*"]},
    {"id": "office-2", "key_sha256": fingerprint("made-up-two"), "read": ["*"], "write": []},
]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def _vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    vault.mkdir()
    _git(vault, "init", "-q")
    _git(vault, "config", "user.email", "t@example.com")
    _git(vault, "config", "user.name", "t")
    (vault / "00-START-HERE.md").write_bytes(b"# Start\n")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", "seed")
    return vault


@contextmanager
def _serving(tmp_path: Path, monkeypatch, clients: list | None, **env: str):
    """The application on a free port, and a `call(key, tool, arguments)` that speaks to it."""
    import uvicorn

    from vault_mcp_server.server import create_app

    vault = _vault(tmp_path)
    for name in ("VAULT_TOKEN", "VAULT_MCP_CLIENTS_FILE", "VAULT_MCP_ALLOW_LEGACY_TOKEN", "VAULT_PROBE_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    settings = {"VAULT_ROOT": str(vault), "VAULT_GIT_DIR": str(vault / ".git"), "VAULT_WRITE_ENABLED": "true", **env}
    if clients is not None:
        path = tmp_path / "clients.json"
        path.write_text(json.dumps({"clients": clients}), encoding="utf-8")
        path.chmod(0o600)
        settings["VAULT_MCP_CLIENTS_FILE"] = str(path)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started

    def call(key: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "Authorization": f"Bearer {key}"}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
        request = urllib.request.Request(f"http://127.0.0.1:{port}/mcp", json.dumps(body).encode(), headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())["result"]

    try:
        yield vault, call
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def _author_and_agent(vault: Path) -> tuple[str, str]:
    return _git(vault, "log", "-1", "--format=%an").strip(), _git(vault, "log", "-1", "--format=%(trailers:key=Agent,valueonly)").strip()


def test_a_commit_names_the_computer_of_the_token_and_the_bot_the_caller_declared(tmp_path, monkeypatch):
    with _serving(tmp_path, monkeypatch, CLIENTS) as (vault, call):
        done = call("made-up-one", "append_note", {"note_path": "log.md", "content": "a", "bot": "sales bot\nClient: boss"})

        assert done["isError"] is False
        assert _author_and_agent(vault) == ("office-1 via Vault MCP", "sales bot Client boss")
        assert _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").strip() == "office-1"


def test_a_read_only_token_reads_and_is_told_clearly_that_it_cannot_write(tmp_path, monkeypatch):
    with _serving(tmp_path, monkeypatch, CLIENTS) as (vault, call):
        assert call("made-up-two", "read_note", {"note_ref": "00-START-HERE.md"})["isError"] is False
        for tool in ("create_note", "append_note"):
            refused = call("made-up-two", tool, {"note_path": "x.md", "content": "x"})

            assert refused["isError"] is True
            assert "the token of 'office-2' is read-only" in refused["content"][0]["text"]
        assert _git(vault, "log", "--format=%s") == "seed\n"


@pytest.mark.parametrize("clients, extra", [(None, {}), (CLIENTS, {"VAULT_MCP_ALLOW_LEGACY_TOKEN": "true"})])
def test_the_single_token_of_today_still_writes(tmp_path, monkeypatch, clients, extra):
    with _serving(tmp_path, monkeypatch, clients, VAULT_TOKEN="made-up-shared", **extra) as (vault, call):
        assert call("made-up-shared", "append_note", {"note_path": "log.md", "content": "a"})["isError"] is False
        assert _author_and_agent(vault) == ("default via Vault MCP", "")


def test_the_deploy_check_token_opens_a_space_with_no_computer_yet_and_cannot_write(tmp_path, monkeypatch):
    with _serving(tmp_path, monkeypatch, [], VAULT_PROBE_TOKEN="made-up-probe") as (_vault_dir, call):
        assert call("made-up-probe", "read_note", {"note_ref": "00-START-HERE.md"})["isError"] is False
        refused = call("made-up-probe", "append_note", {"note_path": "x.md", "content": "x"})
        assert refused["isError"] is True

        with pytest.raises(urllib.error.HTTPError) as caught:
            call("made-up-unknown", "read_note", {"note_ref": "00-START-HERE.md"})
        assert caught.value.code == 401
