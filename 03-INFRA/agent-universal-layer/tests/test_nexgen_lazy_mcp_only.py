"""LAZY_MCP_ONLY allowlist filtering in the lazy-mcp gateway.

Supervisor workers receive a scoped `LAZY_MCP_ONLY=<comma-separated names>` environment variable so a worker
can only discover and start the MCP servers assigned to its unit. Filtering happens where the gateway resolves
its server map (`_lazy_servers` / `served_entry`), folded across case, edge whitespace, and `-` vs `_`, and the
variable itself is stripped from child environments.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LAZY_MCP = Path(__file__).resolve().parents[2] / "agent-universal-layer" / "mcp" / "lazy-mcp.py"

FAKE_SERVER = r"""
import json, os, sys
from pathlib import Path

marker = os.environ.get("FAKE_STARTED_MARKER")
if marker:
    Path(marker).write_text("started", encoding="utf-8")

TOOLS = [
  {"name": "read_thing", "description": "reads a value", "inputSchema": {"type": "object", "properties": {}}},
  {"name": "env", "description": "reports env names", "inputSchema": {"type": "object", "properties": {}}},
  {"name": "write_thing", "description": "writes a value", "inputSchema": {"type": "object", "properties": {"v": {"type": "string"}}}},
]
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    m, rid = req.get("method"), req.get("id")
    if m in ("initialize", "notifications/initialized", "ping"):
        continue
    if m == "tools/list":
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "tools": TOOLS}}
    elif m == "tools/call":
        p = req["params"]
        if p["name"] == "env":
            text = json.dumps(sorted(os.environ))
        elif p["name"] == "write_thing":
            text = "written:" + str((p.get("arguments") or {}).get("v", ""))
        else:
            text = "value:42"
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "content": [{"type": "text", "text": text}]}}
    else:
        out = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nf"}}
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()
"""


def _write_manifest(vault: Path, servers: dict[str, dict]) -> None:
    lines = ["schema_version: 1", "retired_servers: []", "servers:"]
    for name, spec in servers.items():
        lines.extend([
            f"  {name}:",
            "    lazy: true",
            f"    command: {json.dumps(sys.executable)}",
            f"    args: [\"-c\", {json.dumps(FAKE_SERVER)}]",
            "    readonly_tools: [read_thing, env]",
            "    timeouts: { startup: 10, tool: 30 }",
            "    targets: [claude, codex, antigravity, opencode]",
        ])
        if spec.get("env"):
            lines.append("    env: " + json.dumps(spec["env"]))
    mcp_dir = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    mcp_dir.mkdir(parents=True, exist_ok=True)
    (mcp_dir / "manifest.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _stop_waiter(proc: subprocess.Popen) -> None:
    if proc.stdin and not proc.stdin.closed:
        proc.stdin.close()
    try:
        proc.wait(timeout=6)
    except subprocess.TimeoutExpired:
        scripts = str(Path(__file__).resolve().parents[2] / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from nexgen_core.processes import force_stop_process_tree

        force_stop_process_tree(proc, process_group=proc.pid if os.name == "posix" else None)
    for stream in (proc.stdout, proc.stderr):
        if stream:
            stream.close()


class _Client:
    """Subprocess gateway client with explicit control over LAZY_MCP_ONLY."""

    def __init__(self, tmp_path: Path, servers: dict[str, dict], *, only: str | None) -> None:
        vault = tmp_path / "vault"
        _write_manifest(vault, servers)
        self.audit = tmp_path / "audit.jsonl"
        env = dict(os.environ)
        env["AGENT_VAULT_DATA"] = str(vault)
        env["LAZY_MCP_LOG"] = str(self.audit)
        env["LAZY_MCP_CLI"] = "claude"
        if only is None:
            env.pop("LAZY_MCP_ONLY", None)
        else:
            env["LAZY_MCP_ONLY"] = only
        self.proc = subprocess.Popen(
            [sys.executable, str(LAZY_MCP)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
            start_new_session=os.name == "posix",
        )
        self._rid = 0

    def ask(self, meta_tool: str, **arguments) -> dict:
        self._rid += 1
        req = {
            "jsonrpc": "2.0",
            "id": self._rid,
            "method": "tools/call",
            "params": {"name": meta_tool, "arguments": arguments},
        }
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["result"]

    def text(self, result: dict) -> str:
        return result["content"][0]["text"]

    def close(self) -> None:
        _stop_waiter(self.proc)


@pytest.fixture
def gateway(tmp_path: Path):
    clients: list[_Client] = []

    def start(servers: dict[str, dict], *, only: str | None) -> _Client:
        client = _Client(tmp_path, servers, only=only)
        clients.append(client)
        return client

    yield start
    for client in clients:
        client.close()


@pytest.mark.parametrize("empty_value", ["", " ,  , "])
def test_an_empty_allowlist_hides_every_server_and_blocks_every_start(tmp_path: Path, gateway, empty_value: str):
    """An explicit empty LAZY_MCP_ONLY grants zero servers, so listing and calls see nothing and spawn nothing."""
    marker = tmp_path / "alpha.started"
    client = gateway({"alpha": {"env": {"FAKE_STARTED_MARKER": str(marker)}}}, only=empty_value)

    listed = json.loads(client.text(client.ask("lazy_list")))
    loaded = client.ask("lazy_load", server="alpha", tool="read_thing")
    called = client.ask("lazy_call", server="alpha", tool="read_thing", arguments={})
    mutated = client.ask("lazy_mutate", server="alpha", tool="write_thing", arguments={"v": "x"}, confirm=True)

    assert listed["servers"] == {}
    assert loaded["isError"] is True and "unknown lazy server: alpha" in client.text(loaded)
    assert called["isError"] is True and "unknown lazy server: alpha" in client.text(called)
    assert mutated["isError"] is True and "unknown lazy server: alpha" in client.text(mutated)
    assert not marker.exists(), "an excluded server must never be spawned"


def test_an_unknown_name_in_the_allowlist_is_ignored_and_flagged_in_the_audit_log(gateway):
    """An undeclared name in LAZY_MCP_ONLY must not break the gateway and must leave a single audit trail entry."""
    client = gateway({"alpha": {}}, only="alpha, ghost_server")

    listed = json.loads(client.text(client.ask("lazy_list")))
    called = client.ask("lazy_call", server="alpha", tool="read_thing", arguments={})

    assert list(listed["servers"]) == ["alpha"]
    assert called.get("isError") is not True and client.text(called) == "value:42"
    entries = [json.loads(line) for line in client.audit.read_text(encoding="utf-8").splitlines() if line]
    unknown_rows = [e for e in entries if e.get("action") == "only_unknown"]
    assert len(unknown_rows) == 1
    assert unknown_rows[0]["server"] == "ghost_server"


def test_a_server_outside_the_allowlist_fails_like_a_nonexistent_server_without_leaking_existence(tmp_path: Path, gateway):
    """Requests targeting a hidden manifest server must produce the exact same error shape as an unknown name."""
    hidden_marker = tmp_path / "beta.started"
    client = gateway(
        {"alpha": {}, "beta": {"env": {"FAKE_STARTED_MARKER": str(hidden_marker)}}},
        only="alpha",
    )

    listed = json.loads(client.text(client.ask("lazy_list")))
    hidden_load = client.ask("lazy_load", server="beta", tool="read_thing")
    missing_load = client.ask("lazy_load", server="never_existed", tool="read_thing")
    hidden_call = client.ask("lazy_call", server="beta", tool="read_thing", arguments={})
    missing_call = client.ask("lazy_call", server="never_existed", tool="read_thing", arguments={})
    hidden_mutate = client.ask("lazy_mutate", server="beta", tool="write_thing", arguments={"v": "x"}, confirm=True)

    assert list(listed["servers"]) == ["alpha"]
    assert client.text(hidden_load).replace("beta", "<NAME>") == client.text(missing_load).replace("never_existed", "<NAME>")
    assert client.text(hidden_call).replace("beta", "<NAME>") == client.text(missing_call).replace("never_existed", "<NAME>")
    assert hidden_mutate["isError"] is True and "Servers: alpha" in client.text(hidden_mutate)
    assert "beta" not in client.text(missing_load)
    assert not hidden_marker.exists(), "a filtered-out server must never be spawned"


def test_a_server_in_the_allowlist_is_listed_loaded_and_callable(gateway):
    """Allowed servers work end-to-end through lazy_list, lazy_load, lazy_call, and lazy_mutate."""
    client = gateway({"alpha": {}, "beta": {}}, only="alpha")

    listed = json.loads(client.text(client.ask("lazy_list")))
    loaded = json.loads(client.text(client.ask("lazy_load", server="alpha", tool="write_thing")))
    read = client.ask("lazy_call", server="alpha", tool="read_thing", arguments={})
    wrote = client.ask("lazy_mutate", server="alpha", tool="write_thing", arguments={"v": "ok"}, confirm=True)

    assert list(listed["servers"]) == ["alpha"]
    assert loaded["name"] == "write_thing" and "inputSchema" in loaded
    assert read.get("isError") is not True and client.text(read) == "value:42"
    assert wrote.get("isError") is not True and client.text(wrote) == "written:ok"


def test_without_the_variable_every_lazy_server_is_listed_as_before(gateway):
    """When LAZY_MCP_ONLY is unset, the gateway exposes all lazy servers identically to pre-filter behaviour."""
    client = gateway({"alpha": {}, "beta": {}}, only=None)

    listed = json.loads(client.text(client.ask("lazy_list")))

    assert sorted(listed["servers"]) == ["alpha", "beta"]


def test_vault_ocr_with_mixed_case_spaces_and_underscore_matches_vault_ocr_manifest_key(gateway):
    """Allowlist matching ignores case, edge whitespace, and '-' vs '_' differences such as Vault_OCR -> vault-ocr."""
    client = gateway({"vault-ocr": {}, "beta": {}}, only="  Vault_OCR  ")

    listed = json.loads(client.text(client.ask("lazy_list")))
    called = client.ask("lazy_call", server="vault-ocr", tool="read_thing", arguments={})

    assert list(listed["servers"]) == ["vault-ocr"]
    assert called.get("isError") is not True and client.text(called) == "value:42"


def test_the_child_server_does_not_inherit_lazy_mcp_only(gateway):
    """Child processes must not inherit LAZY_MCP_ONLY, which is gateway control policy rather than server config."""
    client = gateway({"alpha": {}}, only="alpha")

    names = set(json.loads(client.text(client.ask("lazy_call", server="alpha", tool="env", arguments={}))))

    assert "LAZY_MCP_ONLY" not in names


def test_served_entry_enforces_the_same_allowlist_and_name_folding(tmp_path: Path, monkeypatch):
    """Direct consumers of served_entry (such as mcp-trim) cannot bypass LAZY_MCP_ONLY."""
    vault = tmp_path / "vault"
    _write_manifest(vault, {"vault-ocr": {}, "beta": {}})
    monkeypatch.setenv("AGENT_VAULT_DATA", str(vault))
    monkeypatch.setenv("LAZY_MCP_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("LAZY_MCP_ONLY", "Vault_OCR")

    spec = importlib.util.spec_from_file_location("lazy_mcp_only_served_entry", LAZY_MCP)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    before_path = sys.path[:]
    try:
        spec.loader.exec_module(mod)
        assert mod.served_entry("vault-ocr") is not None
        assert mod.served_entry("beta") is None
    finally:
        mod.WAITER.shutdown()
        sys.modules.pop(spec.name, None)
        sys.path[:] = before_path
