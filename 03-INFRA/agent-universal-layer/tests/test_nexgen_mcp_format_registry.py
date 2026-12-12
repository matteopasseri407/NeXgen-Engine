"""Pin the global MCP path and native entry envelope for each served CLI."""
from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.jsonc import parse_jsonc  # noqa: E402
from nexgen_core.mcp_render.format_registry import MCP_FORMATS  # noqa: E402
from nexgen_core.mcp_render.dsh_profiles import load_yaml  # noqa: E402
from nexgen_core.paths import dsh_profile_patch  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

MANIFEST = """schema_version: 1
retired_servers: []
servers:
  local_probe:
    tier: core
    transport: stdio
    command: python
    args: ["-m", "format_probe"]
    env: {FORMAT_PROBE: "1"}
  remote_probe:
    tier: core
    transport: http
    url: https://example.invalid/mcp
    auth: {type: bearer, env: DEMO_TOKEN}
"""


def _renderer(tmp_path: Path, cli: str) -> McpRenderer:
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    renderer = McpRenderer(vault_data=vault, engine_root=tmp_path / "engine", home=home)
    if cli == "openclaw":
        config = home / MCP_FORMATS[cli]["path"]
        config.parent.mkdir(parents=True)
        config.write_text("{}\n", encoding="utf-8")
    if cli == "dsh":
        for profile in MCP_FORMATS[cli]["profiles"]:
            patch = dsh_profile_patch(home, profile)
            patch.parent.mkdir(parents=True)
            patch.write_text("[]\n", encoding="utf-8")
        (home / ".dsh" / ".anonymous-user-id").write_text("anonymous\n", encoding="utf-8")
    return renderer


def _at(data: dict, keys: tuple[str, ...]) -> dict:
    for key in keys:
        data = data[key]
    return data


def test_claude_global_mcp_format(tmp_path: Path) -> None:
    item = MCP_FORMATS["claude"]
    renderer = _renderer(tmp_path, "claude")
    assert renderer.render_claude(write=True)[0]
    path = renderer.home / item["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    servers = _at(data, item["root"])
    assert set(servers) == {"local_probe", "remote_probe"}
    assert set(item["stdio"]) <= servers["local_probe"].keys()
    assert set(item["remote"]) <= servers["remote_probe"].keys()


def test_codex_global_mcp_format(tmp_path: Path) -> None:
    item = MCP_FORMATS["codex"]
    renderer = _renderer(tmp_path, "codex")
    assert renderer.render_codex(write=True)[0]
    data = tomllib.loads((renderer.home / item["path"]).read_text(encoding="utf-8"))
    servers = _at(data, item["root"])
    assert set(servers) == {"local_probe", "remote_probe"}
    assert set(item["stdio"]) <= servers["local_probe"].keys()
    assert set(item["remote"]) <= servers["remote_probe"].keys()


def test_opencode_v1_global_mcp_format(tmp_path: Path, opencode_dialect) -> None:
    item = MCP_FORMATS["opencode_v1"]
    opencode_dialect("1.18.24")
    renderer = _renderer(tmp_path, "opencode_v1")
    config = renderer.opencode_config_path()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"mcp": {"legacy": {"type": "local", "command": ["old"]}}}), encoding="utf-8")
    assert renderer.render_opencode(write=True)[0]
    data = parse_jsonc((renderer.home / item["path"]).read_text(encoding="utf-8"))
    assert set(data["mcp"]) == {"servers"}
    servers = _at(data, MCP_FORMATS["opencode_v2"]["root"])
    assert {"local_probe", "remote_probe", "legacy"} <= servers.keys()
    assert set(MCP_FORMATS["opencode_v2"]["stdio"]) <= servers["local_probe"].keys()
    assert set(MCP_FORMATS["opencode_v2"]["remote"]) <= servers["remote_probe"].keys()
    assert "permissions" not in data


def test_opencode_v2_global_mcp_format(tmp_path: Path, opencode_dialect) -> None:
    item = MCP_FORMATS["opencode_v2"]
    opencode_dialect("2.5.0")
    renderer = _renderer(tmp_path, "opencode_v2")
    assert renderer.render_opencode(write=True)[0]
    data = parse_jsonc((renderer.home / item["path"]).read_text(encoding="utf-8"))
    servers = _at(data, item["root"])
    assert set(servers) == {"local_probe", "remote_probe"}
    assert set(item["stdio"]) <= servers["local_probe"].keys()
    assert set(item["remote"]) <= servers["remote_probe"].keys()


def test_openclaw_global_mcp_format(tmp_path: Path) -> None:
    item = MCP_FORMATS["openclaw"]
    renderer = _renderer(tmp_path, "openclaw")
    assert renderer.render_openclaw(write=True)[0]
    data = json.loads((renderer.home / item["path"]).read_text(encoding="utf-8"))
    servers = _at(data, item["root"])
    assert set(servers) == {"local_probe", "remote_probe"}
    assert set(item["stdio"]) <= servers["local_probe"].keys()
    assert set(item["remote"]) <= servers["remote_probe"].keys()


def test_antigravity_global_mcp_format(tmp_path: Path, monkeypatch) -> None:
    item = MCP_FORMATS["antigravity"]
    secret = "registry-test-token-must-not-be-written"
    monkeypatch.setenv("DEMO_TOKEN", secret)
    renderer = _renderer(tmp_path, "antigravity")
    assert renderer.render_antigravity(write=True)[0]
    path = renderer.home / item["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    servers = _at(data, item["root"])
    assert set(servers) == {"local_probe", "remote_probe"}
    assert set(item["stdio"]) <= servers["local_probe"].keys()
    remote = servers["remote_probe"]
    assert set(item["remote"]) <= remote.keys()
    assert not set(item["native_remote"]) & remote.keys()
    assert Path(remote["args"][0]).name == "mcp-http-bridge.mjs"
    assert remote["args"][1:3] == ["https://example.invalid/mcp", "DEMO_TOKEN"]
    assert secret not in path.read_text(encoding="utf-8")


def test_dsh_profile_mcp_formats(tmp_path: Path) -> None:
    item = MCP_FORMATS["dsh"]
    renderer = _renderer(tmp_path, "dsh")
    assert renderer.render_dsh(write=True)[0]
    for profile in item["profiles"]:
        patch = dsh_profile_patch(renderer.home, profile)
        assert patch == renderer.home / item["path"].format(profile=profile)
        entries = load_yaml(patch.read_text(encoding="utf-8"))
        if profile in item["manager_profiles"]:
            manager = next(entry for entry in entries if entry.get("id") == "mcp-manager")
            servers = manager["config"]["servers"]
            assert set(servers) == {"local_probe", "remote_probe"}
            assert set(item["stdio"]) <= servers["local_probe"].keys()
            assert set(item["remote"]) <= servers["remote_probe"].keys()
        else:
            configs = [row["config"] for entry in entries for row in entry.get("insert", [])]
            assert any(row.get("serverName") == "local_probe" for row in configs)
            assert any(row.get("serverName") == "remote_probe" for row in configs)
