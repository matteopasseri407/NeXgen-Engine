"""`nexgen mcp plan --inside`: the servers behind the gateway, with their use on this machine.

The owner sees only `lazy-mcp` in a CLI's server list and wants to know what is behind it, what each server
is for, whether it is ever used here and what it lacks to work. The view reads the manifest, the gateway's
own log and the tool names the gateway noted down; it starts no server and prints variable names, never values.
Everything here is fake: a fixture manifest, a hand-written log, a state directory under tmp_path.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import lazy_records, mcp_inside  # noqa: E402
from nexgen_core.cli import build_parser  # noqa: E402

MANIFEST = """schema_version: 1
servers:
  lazy-mcp:
    exposure: eager
    command: python3
    args: ["lazy-mcp.py"]
    targets: [claude, codex]
  vault-library:
    exposure: eager
    url: "https://example.invalid/hook/SEGRETO-NEL-PERCORSO/mcp"
    targets: [claude, codex]
  busy:
    exposure: lazy
    description: "Reads tickets from https://example.invalid/private/path"
    command: npx
    targets: [claude, codex]
  idle:
    exposure: lazy
    url: "https://example.invalid/idle"
    auth: { type: bearer, env: IDLE_TOKEN }
    require_env: IDLE_URL
    targets: [claude]
  n8n-mcp:
    exposure: lazy
    command: npx
    env:
      N8N_API_KEY: "${N8N_API_KEY}"
    targets: [claude]
  switched-off:
    exposure: lazy
    enabled: false
    command: npx
    targets: [claude]
"""


def _line(day: str, server: str, tool: str, action: str) -> str:
    return json.dumps({"ts": f"{day}T10:00:00+0200", "server": server, "tool": tool, "action": action})


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A fake machine: its state directory, its configuration home and a manifest."""
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("AGENT_STATE_DIR", str(state))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("LAZY_MCP_LOG", raising=False)
    for name in ("IDLE_TOKEN", "IDLE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("N8N_API_KEY", "value-that-must-never-be-printed")
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(MANIFEST, encoding="utf-8")
    return manifest, state


def _log(state: Path, *lines: str) -> None:
    (state / "lazy-mcp-audit.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _rows(view: dict) -> dict:
    return {row["server"]: row for row in view["servers"]}


def test_only_what_the_gateway_serves_is_inside(machine):
    manifest, _ = machine

    assert sorted(_rows(mcp_inside.build(manifest))) == ["busy", "idle", "n8n-mcp"]


def test_calls_and_last_use_come_from_this_machines_log(machine):
    manifest, state = machine
    _log(state,
         _line("2026-08-30", "gone-server", "x", "call"),
         _line("2026-09-02", "busy", "list_tickets", "load"),
         _line("2026-09-03", "busy", "list_tickets", "call"),
         "not json at all",
         _line("2026-09-09", "busy", "read_ticket", "call"),
         _line("2026-09-10", "busy", "delete_ticket", "refused"),
         _line("2026-09-11", "idle", "ping", "load"))

    view = mcp_inside.build(manifest)

    assert view["since"] == "2026-08-30"
    busy = _rows(view)["busy"]
    assert (busy["calls"], busy["last_used"], busy["never_used"]) == (2, "2026-09-09", False)
    idle = _rows(view)["idle"]
    assert (idle["calls"], idle["loads"], idle["last_used"], idle["never_used"]) == (0, 1, None, True)
    assert busy["tools"] == ["list_tickets", "read_ticket"] and busy["tools_source"] == "used"
    assert [row["server"] for row in view["servers"]] == ["busy", "idle", "n8n-mcp"]


def test_the_list_the_gateway_noted_wins_over_the_names_in_the_log(machine):
    manifest, state = machine
    _log(state, _line("2026-09-03", "busy", "list_tickets", "call"))
    lazy_records.remember_tools(lazy_records.tools_path(), "busy", ["read_ticket", "list_tickets", "close_ticket"])

    busy = _rows(mcp_inside.build(manifest))["busy"]

    assert busy["tools"] == ["close_ticket", "list_tickets", "read_ticket"]
    assert busy["tools_source"] == "listed"


def test_without_a_log_use_is_unknown_not_never(machine):
    manifest, _ = machine

    view = mcp_inside.build(manifest)

    assert view["since"] is None
    assert all(row["never_used"] is None and row["calls"] is None for row in view["servers"])
    assert "never used" not in mcp_inside.render(view)


def test_missing_variables_are_named_and_no_value_or_address_is_printed(machine):
    manifest, _ = machine

    view = mcp_inside.build(manifest)

    rows = _rows(view)
    assert rows["idle"]["missing_env"] == ["IDLE_URL", "IDLE_TOKEN"]
    assert rows["n8n-mcp"]["missing_env"] == []
    printed = json.dumps(view) + mcp_inside.render(view)
    assert "value-that-must-never-be-printed" not in printed
    assert "example.invalid" not in printed
    assert rows["busy"]["purpose"] == "Reads tickets from [url]"


def test_purpose_falls_back_to_the_engines_module_catalog(machine):
    manifest, _ = machine

    assert "n8n" in _rows(mcp_inside.build(manifest))["n8n-mcp"]["purpose"]
    assert _rows(mcp_inside.build(manifest))["idle"]["purpose"] is None


def test_a_secret_shaped_tool_name_in_the_log_is_not_repeated(machine):
    manifest, state = machine
    secret = "ghp_" + "A1b2" * 9
    _log(state, _line("2026-09-03", "busy", secret, "call"), _line("2026-09-03", "busy", "two words", "call"))

    busy = _rows(mcp_inside.build(manifest))["busy"]

    assert busy["calls"] == 2 and busy["tools"] == [] and busy["tools_source"] is None


def test_one_short_line_per_server_says_since_when_and_for_which_machine(machine):
    manifest, state = machine
    _log(state, _line("2026-08-30", "busy", "list_tickets", "call"))

    text = mcp_inside.render(mcp_inside.build(manifest))

    assert "this machine only" in text
    lines = [line for line in text.splitlines() if line.startswith(("busy:", "idle:", "n8n-mcp:"))]
    assert len(lines) == 3
    assert lines[0].startswith("busy: 1 call(s), last 2026-08-30")
    assert "direct in" not in lines[0]
    assert lines[1].startswith("idle: never used on this machine since 2026-08-30")
    assert "missing IDLE_URL, IDLE_TOKEN" in lines[1]


def test_the_command_has_the_inside_view_and_its_json(machine, monkeypatch, capsys):
    manifest, _ = machine
    monkeypatch.setattr(mcp_inside, "_manifest_path", lambda: manifest)
    args = build_parser().parse_args(["mcp", "plan", "--inside", "--json"])

    assert args.func(args) == 0

    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["changed"] is False and out["scope"] == "this machine only"
    assert [row["server"] for row in out["servers"]] == ["busy", "idle", "n8n-mcp"]


def test_a_missing_manifest_is_an_answer_with_a_remedy(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mcp_inside, "_manifest_path", lambda: tmp_path / "nowhere.yaml")

    assert mcp_inside.main(as_json=True) == 1

    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "nexgen doctor" in out["remedy"]


def test_the_reader_and_the_gateway_agree_on_where_the_log_is(machine, monkeypatch):
    import importlib.util

    gateway = Path(__file__).resolve().parents[1] / "mcp" / "lazy-mcp.py"
    spec = importlib.util.spec_from_file_location("lazy_mcp_paths_under_test", gateway)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "path", sys.path[:])
    spec.loader.exec_module(module)

    assert Path(module._log_path()) == lazy_records.audit_log_path()
    monkeypatch.setenv("LAZY_MCP_LOG", str(machine[1] / "elsewhere.jsonl"))
    assert Path(module._log_path()) == lazy_records.audit_log_path()
    assert lazy_records.tools_path().parent == machine[1]


def test_the_gateway_notes_down_the_visible_tools_of_a_server_it_listed(tmp_path):
    """The one moment a server's tool list is known is when the gateway reads it: the view starts nothing."""
    from test_nexgen_lazy_mcp import FAKE_SERVER, _base_manifest, _rpc, _start_fake, _stop_waiter

    audit = tmp_path / "audit.jsonl"
    manifest = _base_manifest(FAKE_SERVER).replace(
        "  fake:\n    lazy: true", "  fake:\n    lazy: true\n    tools_deny: [write_thing]")
    proc = _start_fake(manifest, tmp_path, audit)
    try:
        _rpc(proc, "tools/call", {"name": "lazy_list", "arguments": {}}, rid=2)
    finally:
        _stop_waiter(proc)

    assert lazy_records.read_tools(lazy_records.tools_path(audit)) == {"fake": ["read_thing"]}


def test_the_sessions_variables_are_looked_up_under_the_engines_home(tmp_path, monkeypatch):
    """A sandbox home (`NEXGEN_HOME`) must not read the real user's `~/.config/environment.d`."""
    lazy_env, _ = mcp_inside._gateway_modules()
    asked: list[str] = []

    def spy(config_home, cache):
        asked.append(config_home)
        return cache, {}

    monkeypatch.setattr(lazy_env, "machine_environment", spy)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("IDLE_TOKEN", raising=False)

    mcp_inside._missing_env({"require_env": "IDLE_TOKEN"})

    assert set(asked) == {str(tmp_path / "sandbox" / ".config")}


def test_a_server_the_role_of_this_computer_leaves_out_is_not_listed(machine, monkeypatch):
    from nexgen_core import modules

    manifest, _state = machine
    manifest.with_name("spaces.yaml").write_text(
        "spaces:\n"
        "  common: {title: Company, connector: vault-library, repo: knowledge-vault, port: 8787, nodes: all}\n"
        "roles:\n"
        "  reader: {mcp: [vault-library, idle]}\n"
        "nodes:\n"
        "  office-1: reader\n", encoding="utf-8")
    monkeypatch.setattr(modules, "current_host", lambda: "office-1")

    assert [row["server"] for row in mcp_inside.build(manifest)["servers"]] == ["idle"]
