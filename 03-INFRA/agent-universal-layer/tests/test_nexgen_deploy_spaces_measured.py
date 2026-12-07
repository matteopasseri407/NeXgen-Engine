"""With one instance per space, the doctor measures each and the read-only guard knows every served folder."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, roles, vault_readonly  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import deploy_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.deploy import alignment, space_units  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout

REGISTRY = ("spaces:\n  common: {title: C, connector: vault-library, repo: knowledge-vault, port: 8787, nodes: all}\n"
            "  administration: {title: A, connector: vault-administration, repo: vault-administration, port: 8788,"
            " nodes: [office-1]}\n")
CURRENT = alignment.Alignment(engine="abc123456", pin="abc123456", deployed="abc123456", answered=True)
BEHIND = alignment.Alignment(engine="abc123456", pin="abc123456", deployed="def789012", answered=True)


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _measured(tmp_path: Path, monkeypatch, *, role: str, states: dict[str, alignment.Alignment]):
    vault = tmp_path / "vault"
    registry = vault / space_units.REGISTRY_RELATIVE
    registry.parent.mkdir(parents=True)
    registry.write_text(REGISTRY, encoding="utf-8")
    asked: list[str] = []

    def measure(*, engine_root, vault_data, mcp_address):
        asked.append(mcp_address)
        return states[mcp_address]

    monkeypatch.setattr(alignment, "measure", measure)
    monkeypatch.setattr(alignment, "deploy_matters", lambda **_kwargs: True)
    monkeypatch.setattr(roles, "declared_role", lambda **_kwargs: role)
    return deploy_checks.check_deploy_alignment(tmp_path, vault, tmp_path), sorted(asked)


def test_the_server_asks_every_instance_and_one_behind_makes_the_line_fail(tmp_path, monkeypatch):
    outcome, asked = _measured(tmp_path, monkeypatch, role=roles.SERVER_ROLE, states={
        "http://127.0.0.1:8787/mcp": CURRENT, "http://127.0.0.1:8788/mcp": BEHIND})

    assert asked == ["http://127.0.0.1:8787/mcp", "http://127.0.0.1:8788/mcp"]
    assert outcome.severity == Severity.BROKEN
    assert "[common]" in outcome.message and "[administration]" in outcome.message and "def789012" in outcome.message
    assert "nexgen deploy vault-mcp" in outcome.action


def test_a_computer_asks_only_the_spaces_it_has_an_address_for(tmp_path, monkeypatch):
    monkeypatch.setenv("VAULT_LIBRARY_URL", "http://127.0.0.1:9001/mcp")
    monkeypatch.delenv("VAULT_ADMINISTRATION_URL", raising=False)

    outcome, asked = _measured(tmp_path, monkeypatch, role=roles.WORKSTATION_ROLE,
                               states={"http://127.0.0.1:9001/mcp": CURRENT})

    assert asked == ["http://127.0.0.1:9001/mcp"] and outcome.severity == Severity.OK
    assert "administration" not in outcome.message


def test_every_served_space_may_write_its_own_folder_and_other_checkouts_may_not(tmp_path):
    engine = tmp_path / "engine"
    folders = {name: tmp_path / "repos" / name for name in ("knowledge-vault", "vault-administration")}
    (engine / "deploy").mkdir(parents=True)
    (engine / "deploy" / ".env").write_text(f"VAULT_WORKTREE_DIR={folders['knowledge-vault']}\n", encoding="utf-8")
    instance = engine / "deploy" / "spaces" / "administration"
    instance.mkdir(parents=True)
    (instance / "instance.env").write_text(f"VAULT_WORKTREE_DIR={folders['vault-administration']}\n", encoding="utf-8")

    def reason(folder: Path):
        return vault_readonly.readonly_reason(folder, home=tmp_path / "home", engine_root=engine, env={})

    assert [reason(folder) for folder in folders.values()] == [None, None]
    assert "vault-library" in reason(tmp_path / "home" / "KnowledgeVault")
