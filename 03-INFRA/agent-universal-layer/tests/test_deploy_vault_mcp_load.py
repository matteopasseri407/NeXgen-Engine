"""Thirty computers write one space at once: nothing is lost and every commit names who wrote it.

The server runs as a real process, started the way a computer without Docker starts it
(`python -m vault_mcp_server`), over a bare repository and worktree under the temporary folder, with one
made-up token per computer. It is the slow test of this server: seconds on Linux, minutes on a loaded
Windows machine, where each of a write's git processes takes most of a second.

A writer that waits too long for the lock is told that nothing was written and to retry; it does, and the
retries are counted. NEXGEN_LOAD_APPENDS sets the appends per computer (default 1) and NEXGEN_LOAD_REPORT
names a file that receives the measured numbers.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server import admin  # noqa: E402

COMPUTERS = [f"office-{number:02d}" for number in range(1, 31)]
APPENDS = int(os.environ.get("NEXGEN_LOAD_APPENDS", "1"))
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BUSY = "retry in a few seconds"
pytestmark = [pytest.mark.slow, pytest.mark.xdist_group("serial")]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, encoding="utf-8",
                          creationflags=NO_WINDOW).stdout


def _repository(tmp_path: Path) -> tuple[Path, Path]:
    bare, worktree = tmp_path / "vault.git", tmp_path / "vault"
    _git("init", "-q", "--bare", "--initial-branch=main", str(bare))
    _git(f"--git-dir={bare}", "config", "core.autocrlf", "false")
    worktree.mkdir()
    (worktree / "Register.md").write_bytes(b"# Register\n")
    named = [f"--git-dir={bare}", f"--work-tree={worktree}", "-c", "user.name=seed", "-c", "user.email=seed@example.com"]
    _git(*named, "add", "-A")
    _git(*named, "commit", "-q", "-m", "seed")
    return bare, worktree


class _Server:
    """The notes server as a child process, stopped by closing its input."""

    def __init__(self, tmp_path: Path, bare: Path, worktree: Path, clients: Path):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        env = {name: value for name, value in os.environ.items() if not name.startswith(("VAULT_", "MCP_"))}
        env.update(
            PYTHONPATH=str(SRC), VAULT_ROOT=str(worktree), VAULT_GIT_DIR=str(bare), VAULT_WRITE_ENABLED="true",
            VAULT_MCP_CLIENTS_FILE=str(clients), VAULT_MCP_STOP_ON_STDIN_CLOSE="true",
            MCP_HOST="127.0.0.1", MCP_PORT=str(self.port),
        )
        self.log = (tmp_path / "server.log").open("wb")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "vault_mcp_server"], env=env, stdin=subprocess.PIPE,
            stdout=self.log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
        )

    def wait_ready(self) -> None:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            assert self.process.poll() is None, "the server stopped at start"
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/healthz", timeout=2).close()
                return
            except (urllib.error.URLError, OSError):
                time.sleep(0.2)
        raise AssertionError("the server did not answer")

    def call(self, key: str, tool: str, arguments: dict) -> dict:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/mcp", json.dumps(body).encode(),
            {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "Authorization": f"Bearer {key}"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read())["result"]

    def stop(self) -> int:
        try:
            self.process.stdin.close()
            return self.process.wait(timeout=60)
        finally:
            if self.process.poll() is None:
                self.process.kill()
            self.log.close()


@pytest.fixture
def served(tmp_path):
    bare, worktree = _repository(tmp_path)
    clients = tmp_path / "access" / "clients.json"
    keys = {name: admin.add_client(clients, name, ["*"], ["*"]) for name in COMPUTERS}
    server = _Server(tmp_path, bare, worktree, clients)
    try:
        server.wait_ready()
        yield server, keys, bare, worktree
    finally:
        if not server.log.closed:
            server.stop()


def _writer(server: _Server, key: str, name: str, stale_hash: str, together: threading.Barrier) -> dict:
    """One computer: its appends, and one update made with a hash that is no longer current."""
    together.wait()
    retries = 0

    def answered(tool: str, arguments: dict) -> dict:
        """The server's answer once it is its turn: "the lock is busy" means ask again."""
        nonlocal retries
        while (done := server.call(key, tool, arguments))["isError"] and BUSY in done["content"][0]["text"]:
            retries += 1
        return done

    for number in range(APPENDS):
        done = answered("append_note", {"note_path": "Register.md", "content": f"- {name} entry {number}", "bot": f"bot {name}"})
        assert not done["isError"], done["content"][0]["text"]
    refused = answered("update_note", {"note_ref": "Register.md", "content": "# lost\n", "expected_hash": stale_hash})
    return {"retries": retries, "refused": refused["isError"], "why": refused["content"][0]["text"]}

def test_thirty_writers_lose_nothing_and_every_commit_names_its_computer(served):
    server, keys, bare, worktree = served
    first = COMPUTERS[0]
    stale = server.call(keys[first], "read_note", {"note_ref": "Register.md"})["structuredContent"]["content_hash"]
    opened = server.call(keys[first], "append_note", {"note_path": "Register.md", "content": "- opened"})
    assert not opened["isError"], opened["content"][0]["text"]
    together = threading.Barrier(len(COMPUTERS))
    started = time.monotonic()

    with ThreadPoolExecutor(max_workers=len(COMPUTERS)) as pool:
        results = list(pool.map(lambda name: _writer(server, keys[name], name, stale, together), COMPUTERS))

    seconds = time.monotonic() - started
    assert all(result["refused"] for result in results)
    assert all("Call read_note and retry" in result["why"] for result in results), results[0]["why"]
    note = _git(f"--git-dir={bare}", "show", "main:Register.md").splitlines()
    wanted = Counter(f"- {name} entry {number}" for name in COMPUTERS for number in range(APPENDS))
    assert Counter(line for line in note if " entry " in line) == wanted
    history = _git(f"--git-dir={bare}", "log", "--format=%an|%(trailers:key=Client,valueonly,separator=%x2C)|%(trailers:key=Agent,valueonly,separator=%x2C)|%s")
    commits = [line.split("|") for line in history.splitlines() if not line.endswith("|seed")]
    assert len(commits) == len(COMPUTERS) * APPENDS + 1
    for author, client, agent, _subject in commits:
        assert author == f"{client} via Vault MCP" and client in COMPUTERS
        assert agent in (f"bot {client}", "")  # empty only for the opening write, which declared none
    assert Counter(client for _a, client, agent, _s in commits if agent) == Counter({name: APPENDS for name in COMPUTERS})
    assert server.stop() == 0, "closing the input stops the server cleanly"
    assert _git(f"--git-dir={bare}", f"--work-tree={worktree}", "status", "--porcelain") == ""
    _report(seconds, len(COMPUTERS) * APPENDS, sum(result["retries"] for result in results))


def _report(seconds: float, writes: int, retries: int) -> None:
    line = (f"{len(COMPUTERS)} writers, {writes} writes and {len(COMPUTERS)} stale updates in {seconds:.1f} s: "
            f"{writes / seconds:.2f} writes/s, {retries} calls told to retry")
    print(line)
    if os.environ.get("NEXGEN_LOAD_REPORT"):
        Path(os.environ["NEXGEN_LOAD_REPORT"]).write_text(line + "\n", encoding="utf-8")
