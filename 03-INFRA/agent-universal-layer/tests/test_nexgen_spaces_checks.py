"""The keys of this computer against its spaces, the plan section, and the skill views a role allows."""
from __future__ import annotations

from spaces_fixtures import ENGINE, EXAMPLE, company

from nexgen_core.checks.space_checks import check_spaces
from nexgen_core.plan import build_sync_plan
from nexgen_core.report import Severity
from nexgen_core.skills import SkillMaterializer

REGISTRY = EXAMPLE.read_text(encoding="utf-8")
SECRET = "not-a-real-value-000"


def _hold(monkeypatch, *names):
    for name in names:
        monkeypatch.setenv(name, SECRET)


def test_a_missing_key_is_a_fault_with_the_command_and_an_extra_one_a_warning(tmp_path, monkeypatch):
    company(tmp_path, monkeypatch, registry=REGISTRY)
    _hold(monkeypatch, "VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN", "VAULT_CLIENT_NDA_TOKEN")

    found = {outcome.id: outcome for outcome in check_spaces(tmp_path / "vault")}

    assert found["spaces.token_missing"].severity == Severity.BROKEN
    assert "nexgen secret set VAULT_ADMINISTRATION_TOKEN --this-host" in found["spaces.token_missing"].action
    assert "VAULT_LIBRARY_TOKEN" not in found["spaces.token_missing"].message
    assert found["spaces.token_extra"].severity == Severity.WARN
    assert "nexgen secret remove VAULT_CLIENT_NDA_TOKEN" in found["spaces.token_extra"].action
    assert found["spaces.address_missing"].severity == Severity.WARN
    assert SECRET not in "".join(f"{o.message}{o.action}" for o in found.values())


def test_exactly_its_own_keys_is_ok_and_no_registry_says_nothing(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)
    _hold(monkeypatch, "VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN",
          "VAULT_ADMINISTRATION_URL", "VAULT_ADMINISTRATION_TOKEN")

    assert [(o.id, o.severity) for o in check_spaces(tmp_path / "vault")] == [("spaces.keys", Severity.OK)]
    (mcp / "spaces.yaml").unlink()
    assert check_spaces(tmp_path / "vault") == []


def test_a_broken_registry_is_a_fault_that_names_the_line(tmp_path, monkeypatch):
    company(tmp_path, monkeypatch, registry="spaces:\n  common:\n    title: x\n")

    (outcome,) = check_spaces(tmp_path / "vault")

    assert outcome.severity == Severity.BROKEN and "line 2" in outcome.message and outcome.action


def test_the_plan_lists_this_computers_spaces_by_name_only(tmp_path, monkeypatch):
    company(tmp_path, monkeypatch, registry=REGISTRY, computer="office-2")
    _hold(monkeypatch, "VAULT_ADMINISTRATION_TOKEN")

    plan = build_sync_plan(home=tmp_path / "home", vault_data=tmp_path / "vault", engine_root=ENGINE).to_dict()

    rows = {row["space"]: row for row in plan["spaces"]}
    assert set(rows) == {"common", "administration"}
    assert rows["administration"]["access"] == "read" and rows["administration"]["token_present"] is True
    assert rows["common"]["token_present"] is False
    assert SECRET not in str(plan)


def test_a_role_leaves_a_skill_without_views_and_takes_back_the_old_ones(tmp_path, monkeypatch):
    mcp = company(tmp_path, monkeypatch, computer="design-1")
    skills = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "skills"
    for name in ("vault-save", "payroll"):
        (skills / name).mkdir(parents=True)
        (skills / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {name}\n---\n", encoding="utf-8")
    (skills / "skills.manifest.yaml").write_text(
        "skills:\n  vault-save:\n    targets: [claude]\n  payroll:\n    targets: [claude]\n", encoding="utf-8")
    mat = SkillMaterializer(vault_data=tmp_path / "vault", engine_root=ENGINE, home=tmp_path / "home")
    mat.materialize(apply=True)
    assert (mat.claude_dir / "payroll" / "SKILL.md").is_file()

    (mcp / "spaces.yaml").write_text(REGISTRY, encoding="utf-8")
    mat.materialize(apply=True)

    assert not (mat.claude_dir / "payroll").exists()
    assert (mat.claude_dir / "vault-save" / "SKILL.md").is_file()
    assert "payroll" not in (mat.active_dir / "INDEX.md").read_text(encoding="utf-8")


def test_folder_rules_under_the_old_name_are_a_warning_that_puts_the_server_first(tmp_path):
    layer = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer"
    layer.mkdir(parents=True)
    (layer / "spaces.yaml").write_text("spaces: []\n", encoding="utf-8")

    (outcome,) = check_spaces(tmp_path / "vault")

    assert (outcome.id, outcome.severity) == ("spaces.rooms_file", Severity.WARN)
    assert outcome.action.index("nexgen deploy vault-mcp") < outcome.action.index("git mv")
    (layer / "rooms.yaml").write_text("rooms: []\n", encoding="utf-8")
    assert [o.severity for o in check_spaces(tmp_path / "vault")] == [Severity.BROKEN]
    (layer / "spaces.yaml").unlink()
    assert check_spaces(tmp_path / "vault") == []
