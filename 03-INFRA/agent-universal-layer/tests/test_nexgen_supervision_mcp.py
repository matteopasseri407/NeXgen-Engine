"""I server MCP che un worker vede: l'isolamento che ogni adattatore promette.

One job: prove that each harness hands a unit exactly the servers its supervisor
named (always-loaded from the harness's global config or lazy from the Vault's
manifest behind `lazy-mcp` with `LAZY_MCP_ONLY`), that a unit with no assignment
gets none, and that `lazy-mcp` alone or any unknown name stops the unit. Every
store in this file is a temporary home of the test's own: no test here may read
the owner's real `.claude.json`, `config.toml`, `.gemini`, `opencode.json`,
`cordis.patch.yml`, or `KnowledgeVault`.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from nexgen_local import supervision_harness as harness
from nexgen_local import supervision_mcp as mcp_plan
from nexgen_local import supervision_permissions as permissions
from nexgen_local import supervision_state as state
from nexgen_local import supervision_turn_launch as launch
from nexgen_local import supervision_windows as windows
from nexgen_local.supervision_adapters import antigravity, base, claude, codex, dsh, openclaw, opencode

MCP_ERROR = mcp_plan.McpAssignmentError
VAULT = {"type": "stdio", "command": "node", "args": ["vault.js"]}
PLAYWRIGHT = {"type": "stdio", "command": "node", "args": ["playwright.js"]}
LAZY_MCP = {
    "type": "stdio",
    "command": "python",
    "args": ["lazy-mcp.py"],
    "env": {"AGENT_VAULT_DATA": r"C:\vault", "LAZY_MCP_CLI": "claude"},
}


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Temporary user home so `resolve_home()` and `mcp_manifest()` stay isolated."""
    place = tmp_path / "home"
    place.mkdir()
    monkeypatch.setenv("NEXGEN_HOME", str(place))
    return place


@pytest.fixture
def vault_manifest(home):
    """Write a temporary Vault MCP manifest with two lazy servers and one eager server."""
    manifest = home / "KnowledgeVault" / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "retired_servers": [],
        "servers": {
            "vault-library": {
                "exposure": "eager", "transport": "stdio", "command": "node", "args": ["vault.js"],
                "targets": ["claude", "codex", "antigravity", "opencode", "openclaw", "dsh"],
            },
            "playwright": {
                "exposure": "lazy", "transport": "stdio", "command": "node", "args": ["pw.js"],
                "targets": ["claude", "codex", "antigravity", "opencode", "openclaw", "dsh"],
            },
            "firecrawl": {
                "exposure": "lazy", "transport": "stdio", "command": "npx", "args": ["-y", "fc"],
                "targets": ["claude", "codex", "antigravity", "opencode", "openclaw", "dsh"],
            },
            "lazy-mcp": {
                "exposure": "eager", "transport": "stdio", "command": "python", "args": ["lazy-mcp.py"],
                "targets": ["claude", "codex", "antigravity", "opencode", "openclaw", "dsh"],
            },
        },
    }
    manifest.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return manifest


@pytest.fixture
def lane(tmp_path, home, monkeypatch):
    monkeypatch.setattr(state, "lane_state_dir", lambda: tmp_path / "lane")
    return tmp_path / "lane"


@pytest.fixture
def folder(lane):
    """One unit's copy folder `<task>/23-unita-prova`, with its plan placed beside it."""
    copy = lane / "supervision" / "20261128-000000-prova" / "23-unita-prova"
    copy.mkdir(parents=True)
    return copy


@pytest.fixture
def task(lane):
    return state.start("prova mcp")["id"]


# --- names, credentials, and plan paths (shared across harnesses) -------------


def test_two_spellings_of_one_server_name_are_the_same_server():
    """`Vault_Library` in Claude Code and `vault_library` in Codex name one server, not two."""
    assert mcp_plan.fold("Vault_Library") == mcp_plan.fold("vault-library")
    assert mcp_plan.fold(" vault library ") == "vault-library"
    assert mcp_plan.assigned(["vault-library", "Vault_Library"]) == ["vault-library"]


def test_an_assignment_in_one_harness_spelling_resolves_the_other_ones_declaration():
    """The supervisor names the server once; each harness answers with its own spelling."""
    chosen = mcp_plan.resolve(["vault-library"], {"vault_library": VAULT}, "Codex")

    assert chosen == {"vault_library": VAULT}


def test_a_name_no_global_configuration_declares_stops_the_unit_and_says_what_exists():
    """A typo must not become a worker without the server it needs, nor one with extras."""
    with pytest.raises(MCP_ERROR) as caught:
        mcp_plan.resolve(["vault-libary"], {"vault-library": VAULT, "playwright": PLAYWRIGHT}, "Codex")

    message = str(caught.value)
    assert "vault-libary" in message, "il rifiuto nomina il nome sbagliato"
    assert "vault-library" in message and "playwright" in message, "e quello che esiste davvero"


@pytest.mark.parametrize("header_value", [
    "Bearer abc123", "bearer abc123", "Basic dXNlcjpwYXNz", "basic xyz", "Token tok_123", "token tok_123",
])
def test_literal_auth_schemes_in_headers_are_refused(header_value):
    """Any Bearer, Basic, or Token header value without `${VAR}` is refused as a literal secret."""
    with pytest.raises(MCP_ERROR):
        mcp_plan.refuse_literal_secrets(
            {"vault-library": {"headers": {"Authorization": header_value}}}, "Claude Code",
        )


def test_a_bearer_written_in_a_header_names_bearer_in_the_refusal():
    """A literal Bearer token copied into a plan file is refused with a clear message."""
    with pytest.raises(MCP_ERROR, match="Bearer"):
        mcp_plan.refuse_literal_secrets(
            {"vault-library": {"headers": {"X-Trace": "Bearer abc123"}}}, "Claude Code",
        )


def test_a_bearer_that_references_a_variable_travels():
    """`${VAR}` is a name, not the credential: Claude Code expands it from its own environment."""
    mcp_plan.refuse_literal_secrets(
        {"vault-library": {"headers": {"Authorization": "Bearer ${VAULT_TOKEN}"}}}, "Claude Code",
    )


def test_a_credential_that_is_a_drive_path_or_existing_absolute_file_is_not_a_secret(tmp_path):
    """Drive-letter paths and real files on disk point to credentials rather than containing them."""
    creds_file = tmp_path / "creds.json"
    creds_file.write_text("{}", encoding="utf-8")
    mcp_plan.refuse_literal_secrets(
        {
            "google-win": {"env": {"GOOGLE_OAUTH_CREDENTIALS": r"C:\x\k.json"}},
            "google-posix-win": {"env": {"GOOGLE_OAUTH_CREDENTIALS": "C:/x/k.json"}},
            "google-real": {"env": {"GOOGLE_OAUTH_CREDENTIALS": str(creds_file.resolve())}},
        },
        "Claude Code",
    )


def test_a_nonexistent_posix_or_tilde_secret_value_is_refused():
    """Strings like `/sk-secret` or `~/secret` that do not exist on disk must not bypass the secret check."""
    for bogus in ("/sk-not-a-real-file", "~/my-secret-token", "sk-plain-value"):
        with pytest.raises(MCP_ERROR, match="API_SECRET"):
            mcp_plan.refuse_literal_secrets({"srv": {"env": {"API_SECRET": bogus}}}, "Claude Code")


def test_a_literal_key_in_an_env_block_is_refused():
    """The env block is the other half of the same rule."""
    with pytest.raises(MCP_ERROR, match="OPENCODE_API_KEY"):
        mcp_plan.refuse_literal_secrets({"dsh": {"env": {"OPENCODE_API_KEY": "sk-abc"}}}, "DeepSeek Harness")


def test_the_plan_lives_beside_the_copy_and_hashes_the_full_folder_path(tmp_path):
    """A plan sits beside the copy and carries an 8-hex sha256 suffix so two units never collide."""
    copy_a = tmp_path / "compito-a" / "23-unita-prova"
    copy_b = tmp_path / "compito-b" / "23-unita-prova"

    plan_a = mcp_plan.plan_path(copy_a, "claude")
    plan_b = mcp_plan.plan_path(copy_b, "claude")

    assert plan_a.parent == copy_a.parent
    assert re.fullmatch(r"62-mcp-claude-23-unita-prova-[0-9a-f]{8}\.json", plan_a.name)
    expected_hash = hashlib.sha256(str(copy_a.resolve()).encode("utf-8")).hexdigest()[:8]
    assert plan_a.name == f"62-mcp-claude-23-unita-prova-{expected_hash}.json"
    assert plan_a.name != plan_b.name


# --- claude: `--mcp-config` with direct servers and scoped `lazy-mcp` --------


@pytest.fixture
def claude_home(tmp_path, monkeypatch, vault_manifest):
    """`$CLAUDE_CONFIG_DIR/.claude.json`: global `vault-library` and `lazy-mcp`, isolated from host."""
    root = tmp_path / "claude-config"
    root.mkdir()
    (root / ".claude.json").write_text(
        json.dumps({"mcpServers": {"vault-library": VAULT, "lazy-mcp": LAZY_MCP}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root))
    return root


def test_claude_with_no_assignment_declares_no_server_at_all(folder, claude_home):
    """Without an assignment, Claude Code receives an empty `mcpServers` map under `--strict-mcp-config`."""
    adapter = claude.ClaudeAdapter()

    adapter.prepare_mcp("", folder, [])

    plan = json.loads(mcp_plan.plan_path(folder, "claude").read_text(encoding="utf-8"))
    assert plan == {"mcpServers": {}}


def test_claude_mounts_only_lazy_mcp_with_lazy_mcp_only_for_one_lazy_server(folder, claude_home):
    """Assigning one lazy server mounts only `lazy-mcp` with `LAZY_MCP_ONLY` set to that server."""
    adapter = claude.ClaudeAdapter()

    adapter.prepare_mcp("", folder, ["playwright"])

    plan = json.loads(mcp_plan.plan_path(folder, "claude").read_text(encoding="utf-8"))
    assert list(plan["mcpServers"]) == ["lazy-mcp"]
    assert plan["mcpServers"]["lazy-mcp"]["env"]["LAZY_MCP_ONLY"] == "playwright"
    assert plan["mcpServers"]["lazy-mcp"]["env"]["AGENT_VAULT_DATA"] == r"C:\vault"


def test_claude_mounts_lazy_and_always_loaded_servers_together(folder, claude_home):
    """Assigning two lazy servers plus one always-loaded server mounts both and scopes `LAZY_MCP_ONLY`."""
    adapter = claude.ClaudeAdapter()

    adapter.prepare_mcp("", folder, ["Playwright", "firecrawl", "vault_library"])

    plan = json.loads(mcp_plan.plan_path(folder, "claude").read_text(encoding="utf-8"))
    assert set(plan["mcpServers"]) == {"lazy-mcp", "vault-library"}
    assert plan["mcpServers"]["lazy-mcp"]["env"]["LAZY_MCP_ONLY"] == "playwright,firecrawl"


def test_claude_refuses_lazy_mcp_assigned_directly(folder, claude_home):
    """Assigning `lazy-mcp` directly is refused so a worker never unlocks the full catalog."""
    with pytest.raises(MCP_ERROR, match="per nome"):
        claude.ClaudeAdapter().prepare_mcp("", folder, ["lazy-mcp"])


def test_claude_refuses_an_undeclared_server_name_and_lists_available(folder, claude_home):
    """An unknown name is refused and the message lists both always-loaded and lazy available servers."""
    with pytest.raises(MCP_ERROR) as caught:
        claude.ClaudeAdapter().prepare_mcp("", folder, ["non-dichiarato"])

    msg = str(caught.value)
    assert "non-dichiarato" in msg
    assert "vault-library" in msg and "playwright" in msg and "firecrawl" in msg


def test_claude_puts_the_plan_and_the_strict_flag_on_the_command(folder, claude_home):
    """`--strict-mcp-config` is what makes the plan exclusive: without it Claude Code adds its own."""
    adapter = claude.ClaudeAdapter()
    adapter.prepare_mcp("", folder, ["vault-library"])
    tab = adapter.tab_argv("claude", folder, "leggi il brief", session="s1")

    argv = adapter.mcp_argv(tab, folder)

    assert argv[0] == "claude"
    assert argv[1:4] == [
        "--mcp-config", str(mcp_plan.plan_path(folder, "claude")), "--strict-mcp-config",
    ]
    assert argv[4] == "--session-id"
    assert argv[-1] == "leggi il brief"


def test_claude_mcp_argv_refuses_when_plan_is_missing(folder, claude_home):
    """`mcp_argv` must fail loudly instead of silently generating an empty plan."""
    with pytest.raises(MCP_ERROR, match="piano MCP dell'unità mancante"):
        claude.ClaudeAdapter().mcp_argv(["claude", "-p", "prompt"], folder)


# --- codex: `-c` switches plus `mcp_servers.lazy_mcp.env.LAZY_MCP_ONLY` -------


@pytest.fixture
def codex_home(tmp_path, monkeypatch, vault_manifest):
    """`$CODEX_HOME/config.toml` with `vault_library` and `lazy_mcp`, isolated from host."""
    root = tmp_path / "codex"
    root.mkdir()
    (root / "config.toml").write_text(
        '[mcp_servers.vault_library]\ncommand = "node"\nargs = ["vault.js"]\n\n'
        '[mcp_servers.lazy_mcp]\ncommand = "python"\nargs = ["lazy-mcp.py"]\n'
        '[mcp_servers.lazy_mcp.env]\nAGENT_VAULT_DATA = "C:\\\\vault"\nLAZY_MCP_CLI = "codex"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("CODEX_HOME", str(root))
    return root


def test_codex_with_no_assignment_switches_every_declared_server_off(folder, codex_home):
    """With no assignment, every declared server including `lazy_mcp` is switched off."""
    adapter = codex.CodexAdapter()

    adapter.prepare_mcp("", folder, [])
    argv = adapter.mcp_argv(["codex", "exec", "leggi il brief"], folder)

    assert "mcp_servers.lazy_mcp.enabled=false" in argv
    assert "mcp_servers.vault_library.enabled=false" in argv
    assert not any("LAZY_MCP_ONLY" in arg for arg in argv)


def test_codex_mounts_only_lazy_mcp_with_lazy_mcp_only_for_one_lazy_server(folder, codex_home):
    """One lazy server enables `lazy_mcp`, passes `LAZY_MCP_ONLY`, and keeps direct servers off."""
    adapter = codex.CodexAdapter()

    adapter.prepare_mcp("", folder, ["playwright"])
    argv = adapter.mcp_argv(["codex", "exec", "leggi il brief"], folder)

    assert argv[1:7] == [
        "-c", "features.apps=false", "-c", "features.plugins=false", "-c", "features.remote_plugin=false",
    ]
    assert "mcp_servers.lazy_mcp.enabled=true" in argv
    assert "mcp_servers.vault_library.enabled=false" in argv
    assert 'mcp_servers.lazy_mcp.env.LAZY_MCP_ONLY="playwright"' in argv


def test_codex_mounts_lazy_and_always_loaded_servers_together(folder, codex_home):
    """Two lazy servers plus one always-loaded server enable both and combine `LAZY_MCP_ONLY`."""
    adapter = codex.CodexAdapter()

    adapter.prepare_mcp("", folder, ["playwright", "Firecrawl", "vault-library"])
    argv = adapter.mcp_argv(["codex", "exec", "leggi il brief"], folder)

    assert "mcp_servers.lazy_mcp.enabled=true" in argv
    assert "mcp_servers.vault_library.enabled=true" in argv
    assert 'mcp_servers.lazy_mcp.env.LAZY_MCP_ONLY="playwright,firecrawl"' in argv


def test_codex_refuses_lazy_mcp_assigned_directly(folder, codex_home):
    """Assigning `lazy-mcp` or `lazy_mcp` directly is refused so the catalog stays closed."""
    with pytest.raises(MCP_ERROR, match="per nome"):
        codex.CodexAdapter().prepare_mcp("", folder, ["lazy_mcp"])


def test_codex_refuses_an_undeclared_server_name_and_lists_available(folder, codex_home):
    """An unknown server name stops Codex preparation and lists available servers."""
    with pytest.raises(MCP_ERROR) as caught:
        codex.CodexAdapter().prepare_mcp("", folder, ["non-dichiarato"])

    msg = str(caught.value)
    assert "non-dichiarato" in msg
    assert "vault_library" in msg and "playwright" in msg


def test_codex_mcp_argv_refuses_when_plan_is_missing(folder, codex_home):
    """`mcp_argv` must fail loudly when the unit has no prepared MCP plan."""
    with pytest.raises(MCP_ERROR, match="piano MCP dell'unità mancante"):
        codex.CodexAdapter().mcp_argv(["codex", "exec", "prompt"], folder)


# --- agy: isolated profile, OS-specific home env, and scoped `lazy-mcp` -----


@pytest.fixture
def agy_home(home, vault_manifest):
    """The owner's agy manifest in the temporary home, with `vault-library` and `lazy-mcp`."""
    manifest = home / ".gemini" / "config" / "mcp_config.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps({"mcpServers": {"vault-library": VAULT, "lazy-mcp": LAZY_MCP}}),
        encoding="utf-8",
    )
    return home


def test_agy_with_no_assignment_gets_an_empty_manifest(folder, agy_home):
    """No assignment writes an empty `mcpServers` object into the unit's profile."""
    profile = antigravity.profile_home(folder)

    antigravity.AntigravityAdapter().prepare_mcp("", folder, [])

    manifest = json.loads((profile / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert manifest == {"mcpServers": {}}


def test_agy_mounts_only_lazy_mcp_with_lazy_mcp_only_for_one_lazy_server(folder, agy_home):
    """One lazy server writes only `lazy-mcp` with `LAZY_MCP_ONLY` into agy's profile."""
    profile = antigravity.profile_home(folder)

    antigravity.AntigravityAdapter().prepare_mcp("", folder, ["playwright"])

    manifest = json.loads((profile / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert list(manifest["mcpServers"]) == ["lazy-mcp"]
    assert manifest["mcpServers"]["lazy-mcp"]["env"]["LAZY_MCP_ONLY"] == "playwright"


def test_agy_mounts_lazy_and_always_loaded_servers_together(folder, agy_home):
    """Two lazy servers plus one always-loaded server mount both in agy's profile."""
    profile = antigravity.profile_home(folder)

    antigravity.AntigravityAdapter().prepare_mcp("", folder, ["playwright", "firecrawl", "vault-library"])

    manifest = json.loads((profile / ".gemini" / "config" / "mcp_config.json").read_text(encoding="utf-8"))
    assert set(manifest["mcpServers"]) == {"lazy-mcp", "vault-library"}
    assert manifest["mcpServers"]["lazy-mcp"]["env"]["LAZY_MCP_ONLY"] == "playwright,firecrawl"


def test_agy_refuses_lazy_mcp_assigned_directly(folder, agy_home):
    """Assigning `lazy-mcp` directly is refused on agy."""
    with pytest.raises(MCP_ERROR, match="per nome"):
        antigravity.AntigravityAdapter().prepare_mcp("", folder, ["lazy-mcp"])


def test_agy_refuses_an_undeclared_server_name_and_lists_available(folder, agy_home):
    """An unknown name is refused on agy and lists available global and lazy servers."""
    with pytest.raises(MCP_ERROR) as caught:
        antigravity.AntigravityAdapter().prepare_mcp("", folder, ["non-dichiarato"])

    msg = str(caught.value)
    assert "non-dichiarato" in msg
    assert "vault-library" in msg and "playwright" in msg


def test_agy_on_windows_sets_only_userprofile_and_not_home(folder, agy_home, pretend_os):
    """On Windows, setting `HOME` breaks git config lookup; `USERPROFILE` alone isolates agy."""
    pretend_os(antigravity, "nt")
    adapter = antigravity.AntigravityAdapter()
    profile = antigravity.profile_home(folder)
    adapter.prepare_mcp("", folder, [])

    env = adapter.mcp_env(folder)

    assert env == {"USERPROFILE": str(profile)}
    assert "HOME" not in env


def test_agy_on_linux_sets_home_and_copies_gitconfig(folder, agy_home, pretend_os):
    """On POSIX, agy needs `HOME`, so `~/.gitconfig` is copied into the profile when present."""
    pretend_os(antigravity, "posix")
    (agy_home / ".gitconfig").write_text("[user]\n\tname = Test\n", encoding="utf-8")
    adapter = antigravity.AntigravityAdapter()
    profile = antigravity.profile_home(folder)

    adapter.prepare_mcp("", folder, [])
    env = adapter.mcp_env(folder)

    assert env == {"HOME": str(profile)}
    assert (profile / ".gitconfig").read_text(encoding="utf-8") == "[user]\n\tname = Test\n"


def test_agy_mcp_env_refuses_when_plan_is_missing(folder, agy_home):
    """`mcp_env` must fail loudly instead of silently creating an empty profile."""
    with pytest.raises(MCP_ERROR, match="piano MCP dell'unità mancante"):
        antigravity.AntigravityAdapter().mcp_env(folder)


def test_agy_reads_the_conversations_of_the_units_profile_once_it_exists(folder, agy_home):
    """A unit with its own profile keeps its conversations there, not in the owner's agy."""
    adapter = antigravity.AntigravityAdapter()
    adapter.prepare_mcp("", folder, [])

    conversations = antigravity._conversations_dir(folder)

    assert conversations == antigravity.profile_home(folder) / ".gemini" / "antigravity-cli" / "conversations"


# --- dsh: headless client rows, credential refusal, and dropped_credentials ---


def _dsh_patch(home: Path, servers: dict) -> Path:
    """Write the `mcp-manager` entry the desktop app keeps, where the adapter reads it."""
    patch = home / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
    patch.parent.mkdir(parents=True)
    patch.write_text(
        yaml.safe_dump([{"id": dsh.MCP_PLUGIN_ID, "config": {"servers": servers}}]),
        encoding="utf-8",
    )
    return patch


@pytest.fixture
def dsh_home(home, monkeypatch, vault_manifest):
    """`$DSH_HOME` is what the harness itself reads, so the adapter must read the same tree."""
    root = home / ".dsh"
    monkeypatch.setenv("DSH_HOME", str(root))
    return root


def test_dsh_with_no_assignment_inserts_no_row(folder, dsh_home):
    """With no assignment, dsh writes an empty server plan and inserts no client row."""
    _dsh_patch(dsh_home.parent, {"vault-library": VAULT, "lazy-mcp": LAZY_MCP})
    adapter = dsh.DshAdapter()

    adapter.prepare_mcp("", folder, [])

    assert dsh._mcp_rows(folder) == []


def test_dsh_mounts_only_lazy_mcp_with_lazy_mcp_only_for_one_lazy_server(folder, dsh_home):
    """One lazy server inserts only the `lazy-mcp` client row with `LAZY_MCP_ONLY`."""
    _dsh_patch(dsh_home.parent, {"vault-library": VAULT, "lazy-mcp": LAZY_MCP})
    adapter = dsh.DshAdapter()

    adapter.prepare_mcp("", folder, ["playwright"])

    rows = dsh._mcp_rows(folder)
    assert len(rows) == 1
    assert [row["id"] for row in rows[0]["insert"]] == ["mcp-client-lazy-mcp"]
    assert rows[0]["insert"][0]["config"]["env"]["LAZY_MCP_ONLY"] == "playwright"


def test_dsh_mounts_lazy_and_always_loaded_servers_together(folder, dsh_home):
    """Two lazy servers plus one always-loaded server insert both clients with scoped `LAZY_MCP_ONLY`."""
    _dsh_patch(dsh_home.parent, {"vault-library": VAULT, "lazy-mcp": LAZY_MCP})
    adapter = dsh.DshAdapter()

    adapter.prepare_mcp("", folder, ["playwright", "firecrawl", "vault-library"])

    clients = {row["config"]["serverName"]: row["config"] for row in dsh._mcp_rows(folder)[0]["insert"]}
    assert set(clients) == {"lazy-mcp", "vault-library"}
    assert clients["lazy-mcp"]["env"]["LAZY_MCP_ONLY"] == "playwright,firecrawl"


def test_dsh_refuses_lazy_mcp_assigned_directly(folder, dsh_home):
    """Assigning `lazy-mcp` directly is refused on dsh."""
    _dsh_patch(dsh_home.parent, {"vault-library": VAULT, "lazy-mcp": LAZY_MCP})
    with pytest.raises(MCP_ERROR, match="per nome"):
        dsh.DshAdapter().prepare_mcp("", folder, ["lazy-mcp"])


def test_dsh_refuses_an_undeclared_server_name_and_lists_available(folder, dsh_home):
    """An unknown name is refused on dsh and lists available global and lazy servers."""
    _dsh_patch(dsh_home.parent, {"vault-library": VAULT, "lazy-mcp": LAZY_MCP})
    with pytest.raises(MCP_ERROR) as caught:
        dsh.DshAdapter().prepare_mcp("", folder, ["non-dichiarato"])

    msg = str(caught.value)
    assert "non-dichiarato" in msg
    assert "vault-library" in msg and "playwright" in msg


def test_dsh_refuses_a_direct_server_whose_header_or_env_needs_the_credential_service(folder, dsh_home):
    """A directly mounted server with `${credential:…}` in headers or env cannot run headless in dsh."""
    _dsh_patch(dsh_home.parent, {
        "vault-http": {
            "transport": "http", "url": "http://127.0.0.1:9999/mcp",
            "headers": {"Authorization": "Bearer ${credential:VAULT_LIBRARY_TOKEN}"},
        },
        "vault-stdio": {
            "transport": "stdio", "command": "node", "args": ["vault.js"],
            "env": {"VAULT_TOKEN": "${credential:VAULT_LIBRARY_TOKEN}", "VAULT_HOME": r"C:\vault"},
        },
    })
    adapter = dsh.DshAdapter()

    with pytest.raises(MCP_ERROR, match="credential"):
        adapter.prepare_mcp("", folder, ["vault-http"])
    with pytest.raises(MCP_ERROR, match="credential"):
        adapter.prepare_mcp("", folder, ["vault-stdio"])


def test_dsh_drops_lazy_mcp_credential_templates_and_records_dropped_and_note(folder, dsh_home):
    """For `lazy-mcp`, `${credential:…}` env vars are removed, named in `dropped_credentials`, and noted."""
    _dsh_patch(dsh_home.parent, {
        "lazy-mcp": {
            "transport": "stdio", "command": "python", "args": ["lazy-mcp.py"],
            "env": {
                "AGENT_VAULT_DATA": r"C:\vault",
                "FIRECRAWL_API_KEY": "${credential:FIRECRAWL_API_KEY}",
                "N8N_MCP_TOKEN": "${credential:N8N_MCP_TOKEN}",
            },
        },
    })
    adapter = dsh.DshAdapter()

    adapter.prepare_mcp("", folder, ["playwright"])

    plan = json.loads(mcp_plan.plan_path(folder, "dsh").read_text(encoding="utf-8"))
    env = plan["servers"]["lazy-mcp"]["env"]
    assert env == {"AGENT_VAULT_DATA": r"C:\vault", "LAZY_MCP_ONLY": "playwright"}
    assert plan["dropped_credentials"] == ["FIRECRAWL_API_KEY", "N8N_MCP_TOKEN"]
    assert "note" in plan and "FIRECRAWL_API_KEY" in plan["note"] and "N8N_MCP_TOKEN" in plan["note"]


# --- opencode: project `opencode.json` replacement-safe `lazy-mcp` entry ------


@pytest.fixture
def opencode_home(home, tmp_path, monkeypatch, vault_manifest):
    """Isolated OpenCode global config (`mcp.servers`) and task for `write_profile`."""
    monkeypatch.setattr(state, "lane_state_dir", lambda: tmp_path / "lane")
    cfg = home / ".config" / "opencode" / "opencode.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({
        "mcp": {
            "servers": {
                "vault-library": {"type": "local", "command": ["node", "vault.js"]},
                "lazy-mcp": {
                    "type": "local",
                    "command": ["python", "lazy-mcp.py"],
                    "environment": {
                        "AGENT_VAULT_DATA": r"C:\vault",
                        "LAZY_MCP_CLI": "opencode",
                        "FIRECRAWL_API_KEY": "must-never-be-copied",
                        "N8N_MCP_TOKEN": "must-never-be-copied",
                        "GITHUB_SECRET": "must-never-be-copied",
                        "DB_PASSWORD": "must-never-be-copied",
                    },
                },
            },
        },
    }), encoding="utf-8")
    monkeypatch.setattr(permissions, "opencode_config_path", lambda home=None: cfg)
    return cfg


def test_opencode_with_no_assignment_disables_all_global_servers_including_lazy_mcp(folder, opencode_home):
    """With no assignment, every global server including `lazy-mcp` is disabled in project config."""
    task_id = state.start("prova opencode")["id"]

    opencode.OpenCodeAdapter().write_profile(task_id, folder, mcp=[])

    servers = json.loads((folder / "opencode.json").read_text(encoding="utf-8"))["mcp"]["servers"]
    assert servers["vault-library"]["disabled"] is True
    assert servers["lazy-mcp"]["disabled"] is True
    assert "environment" not in servers["lazy-mcp"]


def test_opencode_mounts_only_lazy_mcp_with_lazy_mcp_only_and_non_secret_env(folder, opencode_home):
    """OpenCode replaces the entire server entry, so `lazy-mcp` repeats safe env keys and drops secrets."""
    task_id = state.start("prova opencode")["id"]

    opencode.OpenCodeAdapter().write_profile(task_id, folder, mcp=["playwright"])

    servers = json.loads((folder / "opencode.json").read_text(encoding="utf-8"))["mcp"]["servers"]
    assert servers["vault-library"]["disabled"] is True
    lazy_entry = servers["lazy-mcp"]
    assert lazy_entry["disabled"] is False
    assert lazy_entry["environment"] == {
        "AGENT_VAULT_DATA": r"C:\vault",
        "LAZY_MCP_CLI": "opencode",
        "LAZY_MCP_ONLY": "playwright",
    }


def test_opencode_mounts_lazy_and_always_loaded_servers_together(folder, opencode_home):
    """Two lazy servers plus one always-loaded server enable both and write `LAZY_MCP_ONLY`."""
    task_id = state.start("prova opencode")["id"]

    opencode.OpenCodeAdapter().write_profile(
        task_id, folder, mcp=["playwright", "firecrawl", "vault-library"],
    )

    servers = json.loads((folder / "opencode.json").read_text(encoding="utf-8"))["mcp"]["servers"]
    assert "vault-library" not in servers, "server sempre caricato già attivo nel globale"
    assert servers["lazy-mcp"]["disabled"] is False
    assert servers["lazy-mcp"]["environment"]["LAZY_MCP_ONLY"] == "playwright,firecrawl"


def test_opencode_refuses_lazy_mcp_assigned_directly(folder, opencode_home):
    """Assigning `lazy-mcp` directly to an OpenCode unit raises `McpAssignmentError`."""
    task_id = state.start("prova opencode")["id"]

    with pytest.raises(MCP_ERROR, match="per nome"):
        opencode.OpenCodeAdapter().write_profile(task_id, folder, mcp=["lazy-mcp"])


def test_opencode_refuses_an_undeclared_server_name_and_lists_available(folder, opencode_home):
    """An unknown name raises `McpAssignmentError` and lists available servers."""
    task_id = state.start("prova opencode")["id"]

    with pytest.raises(MCP_ERROR) as caught:
        opencode.OpenCodeAdapter().write_profile(task_id, folder, mcp=["non-dichiarato"])

    msg = str(caught.value)
    assert "non-dichiarato" in msg
    assert "vault-library" in msg and "playwright" in msg


# --- openclaw: Gateway always refuses when it mounts at least one server ----


def _gateway(monkeypatch, *, servers=None, returncode: int = 0, stdout: str = "") -> list[list[str]]:
    """Answer `openclaw config get mcp.servers --json` the way the documented CLI does."""
    asked: list[list[str]] = []

    def captured(argv, *, timeout):
        asked.append(list(argv))
        if servers is None:
            return subprocess.CompletedProcess(list(argv), returncode, stdout, "")
        return subprocess.CompletedProcess(list(argv), 0, json.dumps(servers), "")

    monkeypatch.setattr(openclaw.processes, "captured", captured)
    return asked


@pytest.mark.parametrize("assignment", [[], ["vault-library"], ["playwright"], ["lazy-mcp"]])
def test_openclaw_always_refuses_when_gateway_mounts_at_least_one_server(folder, monkeypatch, assignment):
    """Gateway turns cannot isolate MCP per worker, so any non-empty `mcp.servers` refuses every run."""
    _gateway(monkeypatch, servers={"vault-library": VAULT})

    with pytest.raises(MCP_ERROR, match="altro harness"):
        openclaw.OpenClawAdapter().prepare_mcp("", folder, assignment)


def test_openclaw_starts_when_gateway_is_empty_or_unset_and_no_server_is_assigned(folder, monkeypatch):
    """An empty or unset `mcp.servers` with no `--mcp` assignment lets OpenClaw start."""
    _gateway(monkeypatch, servers={})
    assert openclaw.OpenClawAdapter().prepare_mcp("", folder, []) is None

    _gateway(monkeypatch, returncode=1, stdout="")
    assert openclaw.OpenClawAdapter().prepare_mcp("", folder, []) is None


def test_openclaw_refuses_an_assignment_when_gateway_has_no_servers(folder, monkeypatch):
    """An empty Gateway cannot mount per-unit assigned servers."""
    _gateway(monkeypatch, servers={})

    with pytest.raises(MCP_ERROR, match="altro harness"):
        openclaw.OpenClawAdapter().prepare_mcp("", folder, ["vault-library"])


def test_openclaw_refuses_when_the_gateway_cannot_be_read(folder, monkeypatch):
    """An unreadable configuration is not an empty one: the unit must not start on a guess."""
    _gateway(monkeypatch, returncode=2, stdout="")

    with pytest.raises(MCP_ERROR, match="non riesco a leggere"):
        openclaw.OpenClawAdapter().prepare_mcp("", folder, [])


# --- guardian relaunch finds the prepared plan --------------------------------


def test_guardian_relaunch_finds_the_prepared_mcp_plan(lane, claude_home, monkeypatch):
    """When the idle guardian calls `relaunch_turn`, the new process still receives the prepared MCP plan."""
    task_id = state.start("rilancio mcp")["id"]
    copy = lane / "supervision" / task_id / "23-unita-u1"
    copy.mkdir(parents=True)
    state.append_event(task_id, "unit_created", unit="u1", harness="claude", worktree=str(copy), mcp=["playwright"])
    adapter = claude.ClaudeAdapter()
    adapter.prepare_mcp(task_id, copy, ["playwright"])

    seen: dict = {}

    class FakePopen:
        def __init__(self, argv, **kwargs):
            seen["argv"] = list(argv)
            seen["cwd"] = kwargs.get("cwd")
            self.pid = 88

    monkeypatch.setattr(launch.subprocess, "Popen", FakePopen)
    recipe = launch.turn_recipe(adapter, "claude", "s1", "prompt", copy, "", first=False)

    proc = launch.relaunch_turn(task_id, "u1", recipe)

    assert proc.pid == 88
    assert seen["argv"][1:4] == [
        "--mcp-config", str(mcp_plan.plan_path(copy, "claude")), "--strict-mcp-config",
    ]


# --- the contract every adapter inherits & tab env wiring ---------------------


def test_an_adapter_without_the_capability_refuses_instead_of_starting(folder):
    """Starting would hand the worker every server of the owner's global configuration."""
    with pytest.raises(MCP_ERROR, match="non sa limitare"):
        base.Adapter().prepare_mcp("", folder, ["vault-library"])


def test_the_base_argv_and_env_add_nothing_for_a_harness_that_needs_no_isolation(folder):
    """OpenCode's isolation is the project profile, so its command and environment stay as built."""
    adapter = base.Adapter()

    assert adapter.mcp_argv(["opencode", "x"], folder) == ["opencode", "x"]
    assert adapter.mcp_env(folder) == {}


class EnvAdapter:
    """An adapter whose isolation is an environment variable, like agy's `USERPROFILE`."""

    name = "finto"

    def __init__(self, env: dict[str, str]) -> None:
        self.env = env
        self.commands: list[list[str]] = []

    def tab_argv(self, executable, folder, prompt, *, session="", model=""):
        return [executable, "--prompt-interactive", prompt]

    def mcp_argv(self, argv, folder):
        self.commands.append(list(argv))
        return list(argv)

    def mcp_env(self, folder):
        return dict(self.env)


def _opening(folder, task, adapter):
    """Open one tab through `_open_tab` and return what the opener was called with."""
    seen: dict = {}

    def opener(title, argv, *, cwd, marker="", **kwargs):
        seen.update({"title": title, "argv": list(argv), "cwd": cwd, "marker": marker, **kwargs})
        return {"title": title, "pid": 1}

    harness._open_tab(
        task, "prova", folder, "leggi il brief", opener, adapter, "finto", "",
        model="", event="unit_started", extra={},
    )
    return seen


def test_a_tab_carries_the_environment_when_the_adapter_needs_one(folder, task):
    """agy only reads its own manifest through `USERPROFILE`: the tab must be started with it."""
    adapter = EnvAdapter({"USERPROFILE": r"C:\profilo"})

    seen = _opening(folder, task, adapter)

    assert seen["env"] == {"USERPROFILE": r"C:\profilo"}


def test_a_tab_adds_no_environment_when_the_adapter_needs_none(folder, task):
    """Handing an empty `env` would replace the caller's environment with nothing."""
    adapter = EnvAdapter({})

    seen = _opening(folder, task, adapter)

    assert "env" not in seen


def test_a_windows_tab_exports_the_environment_before_the_command(tmp_path, monkeypatch, pretend_os):
    """The shell of the tab is where agy's profile becomes real, so the assignment precedes the call."""
    pretend_os(windows, "nt")
    spawned: list = []
    monkeypatch.setattr(
        windows.subprocess, "Popen",
        lambda argv, **kwargs: spawned.append((list(argv), dict(kwargs))) or SimpleNamespace(pid=7),
    )
    monkeypatch.setattr(
        windows.shutil, "which", lambda name: r"C:\pwsh.exe" if name == "pwsh" else None,
    )

    windows.open_window(
        "esecutore · prova", ["agy", "--prompt-interactive", "leggi"], cwd=tmp_path,
        env={"USERPROFILE": r"C:\p"},
    )

    script = spawned[0][0][3]
    assert "$env:USERPROFILE = 'C:\\p'" in script
    assert script.index("$env:USERPROFILE") < script.index("& 'agy'")


def test_a_windows_tab_refuses_a_variable_name_a_shell_cannot_assign(tmp_path, monkeypatch, pretend_os):
    """A name with a dash is not an assignment: writing it would run something else entirely."""
    pretend_os(windows, "nt")
    monkeypatch.setattr(windows.shutil, "which", lambda name: r"C:\pwsh.exe" if name == "pwsh" else None)

    with pytest.raises(windows.WindowError, match="variabile"):
        windows.open_window(
            "esecutore · prova", ["agy"], cwd=tmp_path, env={"USER-PROFILE": r"C:\p"},
        )
