"""One machine-local switch, one answer: what the generated configs drop, the gateway drops too.

Found on a real machine: switching one connector off in the machine's `mcp-state.json` removed it from every
generated CLI config and left it in `lazy-mcp`'s index, where a `lazy_call` still reached the backend. The
renderer merged the machine's own state before deciding what to mount; the gateway read the declared file
alone, so one opt-out produced two answers.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

MCP_DIR = Path(__file__).resolve().parents[2] / "agent-universal-layer" / "mcp"
LAZY_MCP = MCP_DIR / "lazy-mcp.py"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

import lazy_env  # noqa: E402
import lazy_manifest  # noqa: E402
from nexgen_core.paths import openclaw_config  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

#: One lazy backend that answers `tools/list` and one read: enough to see what the gateway serves.
FAKE_SERVER = r"""
import json, sys
TOOLS = [{"name": "read_thing", "description": "reads", "inputSchema": {"type": "object", "properties": {}}}]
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
        out = {"jsonrpc": "2.0", "id": rid,
               "result": {"resultType": "complete", "content": [{"type": "text", "text": "value:42"}]}}
    else:
        out = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nf"}}
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()
"""


def _server(name: str) -> str:
    code = json.dumps(FAKE_SERVER)
    return (
        f"  {name}:\n"
        "    exposure: lazy\n"
        f"    command: {json.dumps(sys.executable)}\n"
        f"    args: [\"-c\", {code}]\n"
        "    readonly: true\n"
        "    targets: [claude, openclaw]\n"
        "    timeouts: {startup: 15, tool: 30}\n"
    )


#: Two declared connectors, both reachable directly in OpenClaw and behind the gateway elsewhere.
MANIFEST = "schema_version: 1\nretired_servers: []\nservers:\n" + _server("alpha") + _server("beta")


def _write_manifest(vault: Path) -> Path:
    path = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(MANIFEST, encoding="utf-8")
    return path


def _switch_off(name: str, state_dir: Path) -> None:
    """The machine's own opt-out, exactly the file `mcp_state.enable_server` writes."""
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "mcp-state.json").write_text(
        json.dumps({"servers": {name: {"enabled": False}}}, indent=2) + "\n", encoding="utf-8"
    )


class Gateway:
    """The proxy as a caller sees it: one request in, one reply read back."""

    def __init__(self, tmp_path: Path, vault: Path, state_dir: Path):
        env = dict(os.environ)
        env.update({
            "AGENT_VAULT_DATA": str(vault),
            "AGENT_STATE_DIR": str(state_dir),
            "LAZY_MCP_CLI": "claude",
            "LAZY_MCP_LOG": str(tmp_path / "audit.jsonl"),
        })
        self.proc = subprocess.Popen(
            [sys.executable, str(LAZY_MCP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env=env, start_new_session=os.name == "posix",
        )

    def ask(self, rid: int, meta_tool: str, **arguments) -> dict:
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                                          "params": {"name": meta_tool, "arguments": arguments}}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["result"]

    def listing(self) -> dict:
        return json.loads(self.ask(1, "lazy_list")["content"][0]["text"])

    def stop(self) -> None:
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=10)


@pytest.fixture
def gateway_runner(tmp_path):
    made: list[Gateway] = []

    def run(vault: Path, state_dir: Path) -> Gateway:
        gateway = Gateway(tmp_path, vault, state_dir)
        made.append(gateway)
        return gateway

    yield run
    for gateway in made:
        gateway.stop()


def test_the_gateway_withholds_the_connector_this_machine_switched_off(gateway_runner, tmp_path):
    vault = tmp_path / "vault"
    manifest = _write_manifest(vault)
    state_dir = tmp_path / "state"
    _switch_off("beta", state_dir)
    gateway = gateway_runner(vault, state_dir)

    listed = gateway.listing()
    refused = gateway.ask(2, "lazy_call", server="beta", tool="read_thing", arguments={})
    allowed = gateway.ask(3, "lazy_call", server="alpha", tool="read_thing", arguments={})

    assert sorted(listed["servers"]) == ["alpha"], "only the connector this machine switched off is gone"
    assert refused["isError"] is True
    assert "unknown lazy server: beta" in refused["content"][0]["text"]
    assert allowed["content"][0]["text"] == "value:42", "the other connector is untouched"
    assert manifest.read_text(encoding="utf-8") == MANIFEST, "the switch is the machine's, the declared file is not edited"


def test_a_machine_that_declares_no_switch_serves_every_declared_connector(gateway_runner, tmp_path):
    """The opt-out is the machine's own file: without one, nothing is hidden."""
    vault = tmp_path / "vault"
    _write_manifest(vault)
    gateway = gateway_runner(vault, tmp_path / "state-never-written")

    assert sorted(gateway.listing()["servers"]) == ["alpha", "beta"]


def test_the_direct_openclaw_file_drops_only_the_switched_off_connector(tmp_path):
    """The direct half of the same opt-out, in OpenClaw's own `mcp.servers` table."""
    from nexgen_core.mcp_state import enable_server

    vault = tmp_path / "vault"
    _write_manifest(vault)
    home = tmp_path / "home"
    home.mkdir()
    enable_server("beta", enabled=False, home=home)
    cfg = openclaw_config(home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"mcp": {"servers": {}}}), encoding="utf-8")

    renderer = McpRenderer(vault_data=vault, engine_root=tmp_path / "engine", home=home)
    assert renderer.render_openclaw(write=True)[0]

    mounted = json.loads(cfg.read_text(encoding="utf-8"))["mcp"]["servers"]
    assert "alpha" in mounted
    assert "beta" not in mounted


def test_a_broken_trial_file_does_not_resurrect_the_switched_off_connector(tmp_path, monkeypatch):
    """The trials and the machine's own switches fail apart: one source breaking must not undo the other.

    Returning the declaration untouched on a trials fault would hand the gateway a connector the generated
    configs had already dropped, which is the same one-opt-out-two-answers bug in a rarer shape.
    """
    from nexgen_core import mcp_trials

    state_dir = tmp_path / "state"
    _switch_off("beta", state_dir)
    monkeypatch.setenv("AGENT_STATE_DIR", str(state_dir))
    monkeypatch.setenv("LAZY_MCP_CLI", "claude")
    monkeypatch.delenv("LAZY_MCP_ONLY", raising=False)

    def broken_trial_file(*_args, **_kwargs):
        raise RuntimeError("mcp-trials.json could not be read")

    monkeypatch.setattr(mcp_trials, "overlay", broken_trial_file)
    declared = {
        name: {"exposure": "lazy", "targets": ["claude"], "command": sys.executable, "args": ["-c", "pass"]}
        for name in ("alpha", "beta")
    }
    manifest = lazy_manifest.machine_manifest({"servers": declared})
    served = lazy_manifest.lazy_servers(manifest, {}, lazy_env.Credentials(lambda: {}), lambda text: text)

    assert sorted(manifest["servers"]) == ["alpha", "beta"], "a local choice annotates a name, never deletes it"
    assert manifest["servers"]["beta"]["enabled"] is False, "the switch is applied even without the trials"
    assert sorted(served) == ["alpha"], "a broken trial file never serves a connector this machine switched off"
