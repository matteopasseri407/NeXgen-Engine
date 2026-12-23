"""The team's roles are data: one YAML file each, listed in team.yaml.

These tests pin the shipped files (all valid, neutral, carrying the rules every
bot shares) and the errors a broken file produces, named by file and field.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENGINE / "scripts"))

from nexgen_core import i18n, team_roles  # noqa: E402 - sys.path shim for cloned checkout

SHIPPED = ENGINE / "agent-universal-layer" / "team"


@pytest.fixture(autouse=True)
def _english():
    """The messages under test are the engine's own: a machine set to Italian must not turn them red."""
    i18n.set_language("en")

VALID = """\
id: scout
name: Scout
purpose: Looks around and reports.
lives: any
tier: light
soul: |
  Look, then report.
skills: [vault-save]
mcp: [vault-library]
spaces:
  read: [01-NOTES]
  write: [04-NOW]
pack: core
"""


COMMON = "soul: |\n  Save durable facts to the Vault without being asked.\n"


def _team(tmp_path, roles: dict[str, str], listed: list[str] | None = None) -> Path:
    team = tmp_path / "team"
    (team / "roles").mkdir(parents=True)
    for name, text in roles.items():
        (team / "roles" / f"{name}.yaml").write_text(text, encoding="utf-8")
    ids = listed if listed is not None else list(roles)
    (team / "team.yaml").write_text("roles:\n" + "".join(f"  - {i}\n" for i in ids), encoding="utf-8")
    (team / "common.yaml").write_text(COMMON, encoding="utf-8")
    return team


def test_the_shipped_team_is_three_core_roles_and_three_packs():
    roles = team_roles.load_team(SHIPPED)

    assert [(r.id, r.pack) for r in roles] == [
        ("coordinator", "core"), ("developer", "core"), ("machine", "core"),
        ("automations", "automations"), ("mail", "mail"), ("council", "council"),
        ("local", "local"),
    ]
    assert {r.tier for r in roles} <= {"frontier", "standard", "light", "local"}
    assert {r.id for r in roles if r.tier == "local"} == {"local"}


def test_every_shipped_soul_carries_the_three_common_rules():
    for role in team_roles.load_team(SHIPPED):
        soul = role.soul.lower()
        assert "until the person says you may" in soul, role.id
        assert "vault" in soul and "without being asked" in soul, role.id
        assert "secrets never go in chat" in soul, role.id


def test_the_shared_rules_are_written_once_and_added_after_every_role_soul():
    common = team_roles.load_common(SHIPPED)

    for role in team_roles.load_team(SHIPPED):
        assert role.soul.endswith(common), role.id
    for path in (SHIPPED / "roles").glob("*.yaml"):
        assert "Save durable facts" not in path.read_text(encoding="utf-8"), path.name


def test_the_shared_block_carries_the_habits_every_bot_follows():
    common = team_roles.load_common(SHIPPED).lower()

    assert "no courtesy phrases" in common
    assert "treat access to the person's life with care" in common
    assert "tell the person when you change your own instructions" in common
    assert "ask without blocking" in common and "take the recommendation and say so" in common
    assert "never for money or spending" in common


def test_the_shared_block_stays_short_enough_to_read_every_turn():
    common = team_roles.load_common(SHIPPED)

    assert len(common.splitlines()) <= 7


def test_a_shared_block_that_is_missing_or_empty_is_an_error_named_by_file(tmp_path):
    team = tmp_path / "team"
    team.mkdir()
    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_common(team)
    assert err.value.problems[0].startswith("common.yaml: cannot be read")

    (team / "common.yaml").write_text("soul: ''\n", encoding="utf-8")
    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_common(team)
    assert err.value.problems == ["common.yaml: 'soul' must be the text every bot shares"]


def test_shipped_texts_name_no_person_no_bot_and_no_vendor():
    text = " ".join(p.read_text(encoding="utf-8") for p in (SHIPPED / "roles").glob("*.yaml")).lower()

    for word in ("matteo", "matte", "passeri", "openclaw", "grokbot", "sheska", "hatsume",
                 "claude", "codex", "gpt", "gemini", "anthropic", "openai"):
        assert word not in text, word


def test_a_valid_role_loads_with_its_fields(tmp_path):
    (role,) = team_roles.load_team(_team(tmp_path, {"scout": VALID}))

    assert (role.id, role.lives, role.tier, role.pack) == ("scout", "any", "light", "core")
    assert role.spaces_read == ("01-NOTES",) and role.spaces_write == ("04-NOW",)
    assert role.automations == ()


@pytest.mark.parametrize("old,new,expected", [
    ("tier: light", "tier: claude-opus", "scout.yaml: tier 'claude-opus'"),
    ("lives: any", "lives: moon", "scout.yaml: lives 'moon'"),
    ("id: scout", "id: other", "scout.yaml: id 'other' must match the file name"),
    ("purpose: Looks around and reports.\n", "", "scout.yaml: missing 'purpose'"),
    ("skills: [vault-save]", "skills: vault-save", "scout.yaml: 'skills' must be a list of names"),
])
def test_a_broken_role_is_named_by_file_and_field(tmp_path, old, new, expected):
    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(_team(tmp_path, {"scout": VALID.replace(old, new)}))

    assert any(expected in p for p in err.value.problems), err.value.problems


def test_a_listed_role_without_a_file_and_a_file_nobody_listed_are_both_reported(tmp_path):
    team = _team(tmp_path, {"scout": VALID, "stray": VALID.replace("scout", "stray")}, listed=["scout", "ghost"])

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(team)

    assert "team.yaml lists 'ghost' but roles/ghost.yaml does not exist" in err.value.problems
    assert "roles/stray.yaml is not listed in team.yaml" in err.value.problems


def test_a_file_that_is_not_yaml_is_an_error_not_a_crash(tmp_path):
    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(_team(tmp_path, {"scout": "id: [unclosed"}))

    assert any(p.startswith("scout.yaml: not valid YAML") for p in err.value.problems)


def test_an_automation_needs_a_name_a_schedule_and_a_request(tmp_path):
    bad = VALID + "automations:\n  - name: Daily\n"

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(_team(tmp_path, {"scout": bad}))

    assert any("scout.yaml: automation 'Daily' needs 'when' and 'asks'" in p for p in err.value.problems)


@pytest.mark.parametrize("flags", ["    reserve: maybe\n", "    reserve: true\n    sensitive: true\n"])
def test_a_reserve_is_a_yes_or_no_and_never_goes_with_sensitive_data(tmp_path, flags):
    bad = VALID + "automations:\n  - name: Daily\n    when: '0 9 * * *'\n    asks: Look.\n" + flags

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(_team(tmp_path, {"scout": bad}))

    assert any("scout.yaml: reserve" in p for p in err.value.problems), err.value.problems


def test_the_shipped_health_and_cleanup_rounds_start_behind_a_check_on_the_cheapest_model():
    machine = next(r for r in team_roles.load_team(SHIPPED) if r.id == "machine")

    assert [(a.precheck, a.lightest, a.reserve) for a in machine.automations] == [
        ("nexgen doctor --check", True, True), ("nexgen orca clean --apply --unattended", True, True)]


def test_the_shipped_automations_use_five_field_schedules():
    for role in team_roles.load_team(SHIPPED):
        for automation in role.automations:
            assert re.fullmatch(r"\S+( \S+){4}", automation.when), (role.id, automation.when)


def test_the_automations_role_proposes_dreaming_at_night():
    role = next(r for r in team_roles.load_team(SHIPPED) if r.id == "automations")
    dreaming = next(a for a in role.automations if a.name == "Dreaming")

    assert dreaming.when == "0 3 * * *"
    assert dreaming.precheck == "nexgen vault dream --check"
    assert "nexgen vault dream --last" in dreaming.asks
    assert "vault-groom" in role.skills

def _external_team(tmp_path, name="gestionale", role_id="gestionale-coordinator"):
    team = tmp_path / name
    (team / "roles").mkdir(parents=True)
    (team / "team.yaml").write_text(f"roles:\n  - {role_id}\n", encoding="utf-8")
    (team / "roles" / f"{role_id}.yaml").write_text(
        f"""id: {role_id}
name: Gestionale Coordinator
purpose: Coordinates gestionale work.
lives: any
tier: standard
soul: |
  Use the gestionale skills for real instructions.
skills: [gestionale-skill]
mcp: [gestionale-mcp]
spaces:
  read: [01-NOTES]
  write: []
pack: {name}
""",
        encoding="utf-8",
    )
    return team


def test_external_team_dir_is_loaded_with_its_own_pack(tmp_path):
    extra = _external_team(tmp_path)

    roles = team_roles.load_team(SHIPPED, [extra])

    assert [r.id for r in roles[:3]] == ["coordinator", "developer", "machine"]
    external = [r for r in roles if r.pack == "gestionale"]
    assert [(r.id, r.pack, r.skills, r.mcp) for r in external] == [
        ("gestionale-coordinator", "gestionale", ("gestionale-skill",), ("gestionale-mcp",))]
    assert external[0].soul == "Use the gestionale skills for real instructions."


def test_external_role_id_collision_with_core_is_a_readable_error(tmp_path):
    extra = _external_team(tmp_path, role_id="gestionale-coordinator")
    bad = extra / "roles" / "gestionale-coordinator.yaml"
    bad.write_text(bad.read_text(encoding="utf-8").replace("id: gestionale-coordinator", "id: coordinator")
                   .replace("pack: gestionale", "pack: core", 1), encoding="utf-8")
    (extra / "team.yaml").write_text("roles:\n  - coordinator\n", encoding="utf-8")
    bad.rename(extra / "roles" / "coordinator.yaml")

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(SHIPPED, [extra])

    assert any("collides" in p and "coordinator" in p for p in err.value.problems), err.value.problems


def test_external_role_without_pack_prefix_is_rejected(tmp_path):
    extra = _external_team(tmp_path)
    bad = extra / "roles" / "gestionale-coordinator.yaml"
    bad.write_text(bad.read_text(encoding="utf-8").replace("id: gestionale-coordinator", "id: coordinator-gestionale"), encoding="utf-8")
    (extra / "team.yaml").write_text("roles:\n  - coordinator-gestionale\n", encoding="utf-8")
    bad.rename(extra / "roles" / "coordinator-gestionale.yaml")

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(SHIPPED, [extra])

    assert any("gestionale-" in p and "coordinator-gestionale" in p for p in err.value.problems), err.value.problems


def test_missing_external_team_folder_is_a_warning_not_a_crash(tmp_path):
    warnings = []
    missing = tmp_path / "nope"

    roles = team_roles.load_team(SHIPPED, [missing], warnings=warnings)

    assert [r.id for r in roles] == ["coordinator", "developer", "machine", "automations", "mail", "council", "local"]
    assert len(warnings) == 1 and "nope" in warnings[0]


def test_no_extra_dirs_keeps_neuxgen_roles_unchanged():
    baseline = team_roles.load_team(SHIPPED)
    assert team_roles.load_team(SHIPPED, []) == baseline
    assert team_roles.load_team(SHIPPED, (), warnings=[]) == baseline

def test_external_role_collision_between_two_dirs_is_rejected(tmp_path):
    a = _external_team(tmp_path, name="gestionale", role_id="gestionale-coordinator")
    b = tmp_path / "gestionale2"
    (b / "roles").mkdir(parents=True)
    (b / "team.yaml").write_text("roles:\n  - gestionale-coordinator\n", encoding="utf-8")
    (b / "roles" / "gestionale-coordinator.yaml").write_text(
        (a / "roles" / "gestionale-coordinator.yaml").read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(team_roles.TeamError) as err:
        team_roles.load_team(SHIPPED, [a, b])

    assert any("collides" in p for p in err.value.problems), err.value.problems

def test_external_role_with_real_gestionale_shape_is_accepted(tmp_path):
    # Real shape from gestionale-core PR #47: extra field `pacchetti`, no `spaces`.
    team = tmp_path / "gestionale"
    (team / "roles").mkdir(parents=True)
    (team / "team.yaml").write_text("roles:\n  - gestionale-progettazione\n", encoding="utf-8")
    (team / "roles" / "gestionale-progettazione.yaml").write_text(
        """id: gestionale-progettazione
name: Progettazione
purpose: "Prepara disegni, distinta e documenti di produzione nel gestionale."
lives: server
tier: standard
soul: |
  Sei il bot della progettazione del gestionale. Usa le skill del plugin.
skills: [far-progettazione, far-preventivi]
mcp: [far]
pacchetti: [arredamento]
pack: gestionale
""",
        encoding="utf-8",
    )

    roles = team_roles.load_team(SHIPPED, [team])

    role = next(r for r in roles if r.id == "gestionale-progettazione")
    assert role.pack == "gestionale"
    assert role.spaces_read == () and role.spaces_write == ()
    assert role.skills == ("far-progettazione", "far-preventivi")
    assert role.mcp == ("far",)
