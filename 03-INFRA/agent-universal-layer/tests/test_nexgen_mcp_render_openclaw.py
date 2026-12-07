"""OpenClaw as a served CLI: what its MCP servers put in its own file.

Every test here runs the real renderer against a temporary `openclaw.json`
and reads the JSON that comes out, because the three rules that make OpenClaw
different (resolved URL, explicit `streamable-http`, UTF-8 for Python
children) are exactly the ones a schema refuses or a phantom timeout hides.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.paths import openclaw_config  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

MANIFEST = """schema_version: 1
retired_servers: [old-server]
servers:
  py-tool:
    tier: core
    transport: stdio
    command: python3
    args: ["-m", "demo"]
    env: {DEMO_MODE: headless}
  node-tool:
    tier: core
    transport: stdio
    command: node
    args: ["server.mjs"]
  secret-tool:
    tier: core
    transport: stdio
    command: node
    args: ["secret.mjs"]
    env:
      DEMO_SECRET: "${DEMO_SECRET}"
      AWS_ACCESS_KEY_ID: "${AWS_ACCESS_KEY_ID}"
      DATABASE_URL: "${DATABASE_URL}"
      DEMO_PLAIN: plain
  path-tool:
    tier: core
    transport: stdio
    command: node
    args: ["path.mjs"]
    env:
      VAULT_PATH: "${AGENT_VAULT_DATA}"
  remote:
    tier: core
    transport: http
    url: "${DEMO_URL}/mcp"
    auth: {type: bearer, env: DEMO_TOKEN}
    timeouts: {startup: 12, tool: 90}
  literal-remote:
    tier: core
    transport: http
    url: "https://demo.invalid/mcp"
    auth: {type: bearer, env: DEMO_TOKEN}
    timeouts: {startup: 12, tool: 90}
  vault-library:
    tier: core
    transport: http
    url: "${VAULT_LIBRARY_URL}"
    url_env: VAULT_LIBRARY_URL
    auth: {type: bearer, env: VAULT_LIBRARY_TOKEN}
    timeouts: {startup: 12, tool: 90}
  unresolved:
    tier: core
    transport: http
    url: "${MISSING_URL_FOR_TESTS}"
  trimmed:
    tier: core
    transport: stdio
    command: npx
    args: ["-y", "demo-mcp@1.0.0"]
    tools_deny: [expensive_tool]
"""

#: What OpenClaw itself keeps in the same file: untouched by every test.
USER_FILE = {
    "gateway": {"port": 18789, "bind": "loopback"},
    "agents": {"main": {"model": "anthropic/claude"}},
    "plugins": {"allow": ["browser", "nexgen"], "entries": {"nexgen": {"enabled": True}}},
    "mcp": {
        "servers": {
            "my-own-server": {"command": "node", "args": ["mine.mjs"]},
            "old-server": {"command": "node", "args": ["retired.mjs"]},
        }
    },
}


@pytest.fixture
def renderer(tmp_path: Path, monkeypatch) -> McpRenderer:
    """A renderer over a synthetic vault, with OpenClaw's location overrides cleared."""
    monkeypatch.delenv("OPENCLAW_CONFIG_PATH", raising=False)
    monkeypatch.delenv("OPENCLAW_STATE_DIR", raising=False)
    monkeypatch.setenv("DEMO_URL", "https://demo.invalid")
    monkeypatch.setenv("DEMO_TOKEN", "tok-should-never-be-written")
    monkeypatch.setenv("DEMO_SECRET", "super-secret-value")
    monkeypatch.setenv("VAULT_LIBRARY_URL", "http://127.0.0.1:5678/mcp-deadbeef")
    monkeypatch.setenv("VAULT_LIBRARY_TOKEN", "vault-tok-secret")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIA-SECRET-EXAMPLE")
    monkeypatch.setenv("DATABASE_URL", "postgres://example.invalid/db")
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    return McpRenderer(vault_data=vault, engine_root=tmp_path / "engine", home=home)


def _install_openclaw(renderer: McpRenderer) -> Path:
    """The file OpenClaw would already have on a machine where it is installed."""
    cfg = openclaw_config(renderer.home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(USER_FILE, indent=2), encoding="utf-8")
    return cfg


def _servers(renderer: McpRenderer) -> dict:
    cfg = openclaw_config(renderer.home)
    return json.loads(cfg.read_text(encoding="utf-8"))["mcp"]["servers"]


def test_a_python_server_gets_a_utf8_environment_and_other_commands_do_not(renderer) -> None:
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    servers = _servers(renderer)
    py = servers["py-tool"]
    assert py["env"]["PYTHONUTF8"] == "1"
    assert py["env"]["PYTHONIOENCODING"] == "utf-8"
    assert py["env"]["DEMO_MODE"] == "headless", "the manifest's own environment is kept"
    assert py["args"] == ["-m", "demo"]
    assert py["command"] in ("python3", "python"), "python3 is spelled python on Windows"
    assert "PYTHONUTF8" not in servers["node-tool"].get("env", {})


def test_an_http_server_carries_a_resolved_url_and_the_transport(renderer) -> None:
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    remote = _servers(renderer)["literal-remote"]
    assert remote["url"] == "https://demo.invalid/mcp", "literal URLs are written as http"
    assert remote["transport"] == "streamable-http", "without it the handshake times out"
    assert "${" not in remote["url"]


def test_the_panel_s_own_state_survives_a_render(renderer) -> None:
    """A connector switched off in OpenClaw's own panel stays off.

    `mcp.servers.<name>` carries OpenClaw's per-server state beside the launch fields
    (`enabled`, its OAuth block). Rebuilding the entry from scratch turned a connector
    switched off there back on at the next cycle, with nothing in the action list to
    explain it; the launch fields still come from the manifest.
    """
    cfg = openclaw_config(renderer.home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    user_file = json.loads(json.dumps(USER_FILE))
    user_file["mcp"]["servers"]["node-tool"] = {
        "command": "node",
        "args": ["stale.mjs"],
        "enabled": False,
        "oauth": {"provider": "demo"},
    }
    cfg.write_text(json.dumps(user_file, indent=2), encoding="utf-8")

    assert renderer.render_openclaw(write=True)[0]

    node = _servers(renderer)["node-tool"]
    assert node["enabled"] is False, "the panel's switch survives"
    assert node["oauth"] == {"provider": "demo"}
    assert node["args"] == ["server.mjs"], "the launch fields still come from the manifest"


def test_a_secret_stays_an_environment_reference(renderer) -> None:
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    assert _servers(renderer)["literal-remote"]["headers"] == {"Authorization": "Bearer ${DEMO_TOKEN}"}
    assert "tok-should-never-be-written" not in cfg.read_text(encoding="utf-8")


def test_a_reference_in_a_stdio_environment_stays_a_reference(renderer) -> None:
    """The generic renderer expands `${VAR}`; OpenClaw substitutes it itself.

    Writing the expanded value copied the secret out of the environment and
    into `openclaw.json`, which the engine otherwise never fills with secrets.
    """
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    env = _servers(renderer)["secret-tool"]["env"]
    assert env["DEMO_SECRET"] == "${DEMO_SECRET}"
    assert env["DEMO_PLAIN"] == "plain"
    assert "super-secret-value" not in cfg.read_text(encoding="utf-8")


def test_cloud_credentials_with_unusual_names_also_stay_references(renderer) -> None:
    """A name heuristic let AWS keys and database URLs through; the rule is now the opposite."""
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    env = _servers(renderer)["secret-tool"]["env"]
    assert env["AWS_ACCESS_KEY_ID"] == "${AWS_ACCESS_KEY_ID}"
    assert env["DATABASE_URL"] == "${DATABASE_URL}"
    rendered = cfg.read_text(encoding="utf-8")
    assert "AKIA-SECRET-EXAMPLE" not in rendered
    assert "example.invalid/db" not in rendered


def test_a_non_secret_reference_is_still_resolved(renderer) -> None:
    """A path must not depend on the gateway's own environment, which is not the engine's."""
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    env = _servers(renderer)["path-tool"]["env"]
    assert env["VAULT_PATH"] == str(renderer.vault_data)
    assert "${" not in env["VAULT_PATH"]


def test_the_mcp_renderer_never_touches_the_plugins_block(renderer) -> None:
    """Enabling a plugin is `nexgen openclaw setup`'s job, with the gateway stopped."""
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["plugins"] == USER_FILE["plugins"]


def test_timeouts_become_milliseconds(renderer) -> None:
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    remote = _servers(renderer)["literal-remote"]
    assert remote["connectionTimeoutMs"] == 12000
    assert remote["requestTimeoutMs"] == 90000


def test_a_server_whose_url_variable_is_missing_is_skipped(renderer) -> None:
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    servers = _servers(renderer)
    assert "unresolved" not in servers
    assert all("${MISSING_URL_FOR_TESTS}" not in json.dumps(entry) for entry in servers.values())


def test_tools_deny_becomes_a_tool_filter(renderer) -> None:
    _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    trimmed = _servers(renderer)["trimmed"]
    assert trimmed["toolFilter"] == {"exclude": ["expensive_tool"]}
    # It hides tools, so every CLI mounts it through the one trimming shim.
    assert any("mcp-trim.py" in str(arg) for arg in trimmed["args"])


def test_a_retired_server_disappears_and_the_rest_of_the_file_is_kept(renderer) -> None:
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert "old-server" not in data["mcp"]["servers"], "retired_servers is the removal mechanism"
    assert data["mcp"]["servers"]["my-own-server"] == USER_FILE["mcp"]["servers"]["my-own-server"]
    assert data["gateway"] == USER_FILE["gateway"]
    assert data["agents"] == USER_FILE["agents"]


def test_no_file_is_created_where_openclaw_is_not_installed(renderer) -> None:
    cfg = openclaw_config(renderer.home)
    assert not cfg.exists()

    assert renderer.render_openclaw(write=True)[0]
    assert not cfg.exists(), "the engine patches configurations that exist"
    assert not cfg.parent.exists()


def test_a_second_render_without_changes_leaves_the_file_alone(renderer) -> None:
    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]
    first = cfg.read_bytes()
    backups_after_first = sorted(p.name for p in cfg.parent.glob("*.bak-*"))

    assert renderer.render_openclaw(write=True)[0]
    assert cfg.read_bytes() == first
    assert sorted(p.name for p in cfg.parent.glob("*.bak-*")) == backups_after_first, (
        "a render that changes nothing must not back the file up again"
    )


def test_render_all_covers_openclaw(renderer) -> None:
    _install_openclaw(renderer)

    results = renderer.render_all(write=True)

    assert results["openclaw"] is True, results
    assert "py-tool" in _servers(renderer)


def test_a_config_without_an_mcp_block_still_gets_its_servers(renderer) -> None:
    """A fresh OpenClaw config has no `mcp` table at all: that is not an error."""
    cfg = openclaw_config(renderer.home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"gateway": {"port": 18789}}), encoding="utf-8")

    assert renderer.render_openclaw(write=True)[0]

    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert "py-tool" in data["mcp"]["servers"]
    assert data["gateway"] == {"port": 18789}


def test_the_openclaw_server_is_never_rendered_into_openclaw_itself(renderer) -> None:
    """OpenClaw acts as an MCP server for other CLIs; it must never be given to itself."""
    manifest_file = renderer.vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest_text = manifest_file.read_text(encoding="utf-8")
    manifest_file.write_text(
        manifest_text + "\n  openclaw:\n    tier: core\n    transport: stdio\n    command: openclaw\n    args: ['mcp', 'serve']\n    targets: [claude, codex, antigravity, opencode, openclaw]\n",
        encoding="utf-8",
    )
    cfg = openclaw_config(renderer.home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({
        "mcp": {"servers": {"openclaw": {"command": "openclaw", "args": ["mcp", "serve"]}}},
    }), encoding="utf-8")

    assert renderer.render_openclaw(write=True)[0]

    servers = _servers(renderer)
    assert "openclaw" not in servers


def test_secret_url_rendered_as_stdio_bridge_with_variable_args(renderer) -> None:
    """A server with ${VAR} in url or url_env is rendered as stdio bridge with ${VAR} in args and env."""
    from nexgen_core.mcp_render import IS_WINDOWS
    from nexgen_core.mcp_render.openclaw import is_engine_bridge

    cfg = _install_openclaw(renderer)
    assert renderer.render_openclaw(write=True)[0]

    servers = _servers(renderer)
    vault = servers["vault-library"]
    assert vault["command"] in ("node", "node.exe")
    assert any("mcp-http-bridge.mjs" in str(a) for a in vault["args"])
    assert vault["args"][1] == "${VAULT_LIBRARY_URL}"
    assert vault["args"][2] == "VAULT_LIBRARY_TOKEN"
    assert vault["args"][3] == "mcp-remote@0.1.38"
    assert "url" not in vault
    assert "transport" not in vault
    assert is_engine_bridge(vault) is True

    # Child process receives token and runtime environment as references
    env = vault["env"]
    assert env["VAULT_LIBRARY_TOKEN"] == "${VAULT_LIBRARY_TOKEN}"
    assert env["PATH"] == "${PATH}"
    assert env["HOME"] == "${HOME}"
    if IS_WINDOWS:
        assert env["USERPROFILE"] == "${USERPROFILE}"
        assert env["APPDATA"] == "${APPDATA}"
        assert env["SystemRoot"] == "${SYSTEMROOT}"

    # No secret in the rendered file
    content = cfg.read_text(encoding="utf-8")
    assert "http://127.0.0.1:5678/mcp-deadbeef" not in content
    assert "vault-tok-secret" not in content


def test_render_replaces_old_http_entry_with_bridge_stdio(renderer) -> None:
    """When openclaw.json already has an old http entry with resolved URL, sync replaces it."""
    cfg = openclaw_config(renderer.home)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    old_file = {
        "gateway": {"port": 18789},
        "mcp": {
            "servers": {
                "vault-library": {
                    "url": "http://127.0.0.1:5678/mcp-deadbeef",
                    "transport": "streamable-http",
                    "headers": {"Authorization": "Bearer ${VAULT_LIBRARY_TOKEN}"},
                }
            }
        },
    }
    cfg.write_text(json.dumps(old_file, indent=2), encoding="utf-8")

    assert renderer.render_openclaw(write=True)[0]

    servers = _servers(renderer)
    vault = servers["vault-library"]
    assert vault["command"] in ("node", "node.exe")
    assert "url" not in vault
    assert "transport" not in vault
    assert vault["args"][1] == "${VAULT_LIBRARY_URL}"
    assert vault["env"]["VAULT_LIBRARY_TOKEN"] == "${VAULT_LIBRARY_TOKEN}"
    content = cfg.read_text(encoding="utf-8")
    assert "http://127.0.0.1:5678/mcp-deadbeef" not in content


def test_is_engine_bridge_distinguishes_bridge_from_other_servers() -> None:
    from nexgen_core.mcp_render.openclaw import is_engine_bridge

    assert is_engine_bridge({
        "command": "node",
        "args": ["/path/to/mcp-http-bridge.mjs", "${VAR}", "TOKEN", "mcp-remote@0.1.38"],
    }) is True
    assert is_engine_bridge({"command": "node", "args": ["mine.mjs"]}) is False
    assert is_engine_bridge({"url": "http://example.com"}) is False


