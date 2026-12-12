"""What a computer is given: one connector per space it has, nothing of the others, and nothing new without a file."""
from __future__ import annotations

import json

import yaml

from spaces_fixtures import ENGINE, EXAMPLE, company

from nexgen_core import deposit_env, secret_status
from nexgen_core.config import RUNTIMES, load_mcp_manifest
from nexgen_core.plan import build_sync_plan
from nexgen_core.renderer import McpRenderer
from nexgen_core.skill_manifest import load_entries
from nexgen_core.spaces import node

REGISTRY = EXAMPLE.read_text(encoding="utf-8")
CLIS = (*RUNTIMES, "claude-desktop")


def _addresses(monkeypatch, *spaces):
    for index, space in enumerate(spaces):
        monkeypatch.setenv(f"VAULT_{space}_URL", f"http://127.0.0.1:{8787 + index}/mcp")


def _resolved(tmp_path):
    renderer = McpRenderer(vault_data=tmp_path / "vault", engine_root=ENGINE, home=tmp_path / "home",
                           which=lambda _name: None)
    return renderer, {cli: renderer.load_resolved_servers(cli) for cli in CLIS}


def test_without_a_registry_everything_is_as_before(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch)
    _addresses(monkeypatch, "LIBRARY")
    declared = load_mcp_manifest(mcp / "manifest.yaml")["servers"]

    assert node.effective(declared, mcp / "manifest.yaml") is declared
    assert node.withheld(declared, mcp / "manifest.yaml") == set()
    assert node.skills_allowed(tmp_path / "vault") is None
    plan = build_sync_plan(home=tmp_path / "home", vault_data=tmp_path / "vault", engine_root=ENGINE)
    assert "spaces" not in plan.to_dict()


def test_a_registry_with_only_the_company_space_renders_the_same_connectors(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch)
    _addresses(monkeypatch, "LIBRARY")
    _, before = _resolved(tmp_path)

    (mcp / "spaces.yaml").write_text(REGISTRY.split("  administration:")[0], encoding="utf-8")
    renderer, after = _resolved(tmp_path)

    assert after == before
    assert "vault-library" not in renderer.retired_server_names()


def test_a_given_space_has_the_shape_of_the_company_connector_with_its_own_names(tmp_path, monkeypatch):
    company(tmp_path, monkeypatch, registry=REGISTRY)
    _addresses(monkeypatch, "LIBRARY", "ADMINISTRATION", "CLIENT_NDA")
    _, resolved = _resolved(tmp_path)

    for cli in RUNTIMES:
        common, admin = resolved[cli]["vault-library"], resolved[cli]["vault-administration"]
        assert admin.keys() == common.keys()
        assert admin["url"] == "http://127.0.0.1:8788/mcp" and admin["url_env"] == "VAULT_ADMINISTRATION_URL"
        assert admin["auth"] == {"type": "bearer", "env": "VAULT_ADMINISTRATION_TOKEN"}
        assert "vault-client-nda" not in resolved[cli]
    assert "VAULT_ADMINISTRATION_TOKEN" in deposit_env.rendered_env_names(tmp_path / "vault")
    missing = {item["name"] for item in secret_status.status(tmp_path / "vault")["missing"]}
    assert "VAULT_ADMINISTRATION_TOKEN" in missing and "VAULT_CLIENT_NDA_TOKEN" not in missing


def test_a_revoked_space_leaves_the_cli_config(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)
    _addresses(monkeypatch, "LIBRARY", "ADMINISTRATION")
    target = tmp_path / "home" / ".claude.json"
    renderer, _ = _resolved(tmp_path)
    assert renderer.render_claude(write=True)[0]
    assert "vault-administration" in json.loads(target.read_text(encoding="utf-8"))["mcpServers"]

    (mcp / "spaces.yaml").write_text(REGISTRY.replace("[office-1, server]", "[server]"), encoding="utf-8")
    renderer, _ = _resolved(tmp_path)
    assert renderer.render_claude(write=True)[0]

    names = json.loads(target.read_text(encoding="utf-8"))["mcpServers"]
    assert "vault-administration" not in names and "vault-library" in names


def test_a_computer_without_the_company_space_loses_its_connector_too(tmp_path, monkeypatch):
    company(tmp_path, monkeypatch, registry=REGISTRY.replace("    nodes: all ", "    nodes: [server] "),
            computer="laptop-9")
    _addresses(monkeypatch, "LIBRARY")
    renderer, resolved = _resolved(tmp_path)

    assert all("vault-library" not in servers for servers in resolved.values())
    assert "vault-library" in renderer.retired_server_names()


def test_a_role_narrows_the_mcp_servers_but_never_the_spaces_it_gives(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY, computer="design-1")
    declared = load_mcp_manifest(mcp / "manifest.yaml")["servers"]
    declared["optional-test-server"] = {}
    given = node.effective(declared, mcp / "manifest.yaml")

    kept = {"vault-library", "lazy-mcp", "vault-administration", "vault-client-nda"}
    assert set(given) == kept & (set(declared) | {"vault-administration", "vault-client-nda"})
    assert "optional-test-server" in node.withheld(declared, mcp / "manifest.yaml")


def test_two_roles_render_the_union_of_mcp_and_skill_allowlists(tmp_path, monkeypatch):
    text = REGISTRY.replace("  design-1: project-lead", "  design-1: [project-lead, auditor]")
    text = text.replace("roles:\n", "roles:\n  auditor:\n    spaces:\n      write: [administration]\n    mcp: [vault-library, audit-tool]\n    skills: [audit-skill]\n")
    mcp = company(tmp_path, monkeypatch, registry=text, computer="design-1")
    manifest_path = mcp / "manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["servers"]["audit-tool"] = dict(manifest["servers"]["vault-library"])
    manifest_path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    _addresses(monkeypatch, "LIBRARY", "ADMINISTRATION", "CLIENT_NDA")
    _, resolved = _resolved(tmp_path)

    assert all("audit-tool" in resolved[cli] for cli in RUNTIMES)
    assert all("vault-administration" in resolved[cli] and "vault-client-nda" in resolved[cli]
               for cli in RUNTIMES)
    assert node.skills_allowed(tmp_path / "vault") == {"vault-save", "vault-close", "audit-skill"}
    skills_dir = mcp.parent / "skills"
    skills_dir.mkdir()
    skills = skills_dir / "skills.manifest.yaml"
    skills.write_text("skills:\n" + "".join(f"  {name}: {{origin: vault}}\n" for name in (
        "vault-save", "vault-close", "audit-skill", "unassigned-skill")), encoding="utf-8")
    entries = load_entries(tmp_path / "vault", ENGINE, tmp_path / "library")

    assert {name for name, entry in entries.items() if not entry.withheld} == {
        "vault-save", "vault-close", "audit-skill"}


def test_the_gateway_serves_the_same_computer_view(tmp_path, monkeypatch):
    import sys

    mcp = company(tmp_path, monkeypatch, registry=REGISTRY, computer="design-1")
    monkeypatch.syspath_prepend(str(ENGINE / "agent-universal-layer" / "mcp"))
    import lazy_manifest

    declared = load_mcp_manifest(mcp / "manifest.yaml")["servers"]
    served = lazy_manifest.machine_manifest({"servers": declared}, mcp / "manifest.yaml")["servers"]
    assert "vault-library" in served and "vault-client-nda" in served
    sys.modules.pop("lazy_manifest", None)
