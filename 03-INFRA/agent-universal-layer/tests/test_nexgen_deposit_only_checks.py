"""A key kept only in the deposit is on this computer: every check that asks gets the same answer."""
from __future__ import annotations

import json

import pytest

from nexgen_core import deposit_env, i18n
from nexgen_core.checks import mcp_manifest_checks, security_checks
from nexgen_core.renderer import McpRenderer
from nexgen_core.report import Severity

MANIFEST = {"schema_version": 1, "servers": {"notes": {
    "transport": "http", "tier": "core", "url": "${NOTES_URL}", "require_env": "NOTES_URL",
    "auth": {"type": "bearer", "env": "NOTES_TOKEN"}, "targets": ["claude"]}}}


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A Vault with one notes server and a deposit; nothing about it is in the shell."""
    home, vault = tmp_path / "home", tmp_path / "vault"
    mcp = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    mcp.mkdir(parents=True)
    home.mkdir()
    (mcp / "manifest.yaml").write_text(json.dumps(MANIFEST), encoding="utf-8")
    for name in ("HOME", "USERPROFILE", "NEXGEN_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "secrets.env"))
    for name in ("NOTES_URL", "NOTES_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(security_checks, "_machine_gives", lambda name, home: False)
    monkeypatch.setattr(deposit_env, "_CACHE", ((), {}))
    i18n.set_language("en")

    def deposit(**values: str) -> None:
        path = tmp_path / "secrets.env"
        path.write_text("".join(f"export {k}='{v}'\n" for k, v in values.items()), encoding="utf-8")
        path.chmod(0o600)
        monkeypatch.setattr(deposit_env, "_CACHE", ((), {}))

    return vault, home, deposit


def test_an_address_in_the_deposit_is_not_reported_missing_and_the_server_is_resolved(machine):
    vault, home, deposit = machine
    deposit(NOTES_URL="http://127.0.0.1:9/mcp", NOTES_TOKEN="x")

    assert mcp_manifest_checks.check_mcp_unresolved_refs(vault, home).severity == Severity.OK
    resolved = McpRenderer(vault_data=vault, home=home).load_resolved_servers("claude")
    assert resolved["notes"]["url"] == "http://127.0.0.1:9/mcp"


def test_a_missing_token_is_seen_when_only_the_deposit_has_the_address(machine):
    vault, home, deposit = machine
    deposit(NOTES_URL="http://127.0.0.1:9/mcp")

    outcome = security_checks.check_tokens_in_env(vault, home)

    assert outcome.severity == Severity.BROKEN and "requires NOTES_TOKEN" in outcome.message


def test_a_stored_token_the_shell_lacks_is_not_called_absent(machine):
    vault, home, deposit = machine
    deposit(NOTES_URL="http://127.0.0.1:9/mcp", NOTES_TOKEN="x")

    outcome = security_checks.check_tokens_in_env(vault, home)

    assert "requires NOTES_TOKEN" not in outcome.message
    if outcome.severity != Severity.OK:  # a direct CLI needs it in its shell
        assert "NOTES_TOKEN is stored on this computer" in outcome.message
