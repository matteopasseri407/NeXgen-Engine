"""The team's automations with a reserve model, and the sensitive ones that never have one."""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_orca_world  # noqa: E402
from fake_orca_world import _bot, _run  # noqa: E402

from nexgen_core import team_automations, team_models, team_plan, team_roles  # noqa: E402

TIERS = """\
schema_version: 1
tiers:
  light:
    agent: claude
    model: small-one
    reserve: {agent: codex, model: spare-one}
"""
world = fake_orca_world.world  # the fixture, used by name
HEALTH = "automation:machine:weekly-health-check"
CLEANUP = "automation:machine:daily-end-of-work-cleanup"


def _write_tiers(world, text=TIERS):
    path = team_models.file_path(world.tmp_path / "vault")
    path.write_text(text, encoding="utf-8")


def _plan(world, capsys, monkeypatch, **answers):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=[{**_bot("machine@pc-1"), "name": "Machine pc-1", "agent": "claude"}], **answers)
    code, out = _run(capsys, "orca", "plan", "--json")
    assert code == 0
    return {step["id"]: step for step in json.loads(out)["steps"]}


def _options(step):
    words = shlex.split(step["command"])
    return {word: words[i + 1] for i, word in enumerate(words[:-1]) if word.startswith("--")}


def test_a_round_with_a_reserve_is_proposed_as_a_pair_with_opposite_checks(world, capsys, monkeypatch):
    _write_tiers(world)

    steps = _plan(world, capsys, monkeypatch)
    main, twin = _options(steps[CLEANUP]), _options(steps[CLEANUP + ":reserve"])

    assert main["--precheck"] == "nexgen orca clean --check && nexgen orca quota claude"
    assert twin["--precheck"] == "nexgen orca clean --check && nexgen orca quota claude --missing"
    assert (main["--agent"], main["--model"]) == ("claude", "small-one")
    assert (twin["--agent"], twin["--model"]) == ("codex", "spare-one")
    assert (main["--trigger"], main["--prompt"]) == (twin["--trigger"], twin["--prompt"])
    assert twin["--name"] == main["--name"] + " (reserve)"
    assert HEALTH + ":reserve" in steps


def test_a_twin_added_later_says_which_check_the_first_one_needs(world, capsys, monkeypatch):
    _write_tiers(world)

    steps = _plan(world, capsys, monkeypatch, automations=[{"name": "Machine pc-1: Weekly health check",
                                                             "bot": "Machine pc-1",
                                                             "prompt": "nexgen doctor --json"}])

    assert steps[HEALTH]["status"] == "done" and steps[HEALTH + ":reserve"]["status"] == "todo"
    assert "nexgen orca quota claude" in steps[HEALTH + ":reserve"]["note"]


@pytest.mark.parametrize("tiers", [
    None,  # the person never wrote the file
    "tiers:\n  light: {agent: claude, model: small-one}\n",
    "tiers:\n  light: {agent: claude, model: small-one, reserve: {agent: claude, model: other}}\n",
])
def test_without_a_reserve_on_another_agent_there_is_no_twin_and_no_quota_check(world, capsys, monkeypatch, tiers):
    if tiers:
        _write_tiers(world, tiers)

    steps = _plan(world, capsys, monkeypatch)

    assert not [step for step in steps if step.endswith(":reserve")]
    assert "nexgen orca quota" not in steps[CLEANUP]["command"]


def test_an_agent_orca_lists_no_plan_for_gets_neither_the_quota_check_nor_a_twin(world, capsys, monkeypatch):
    _write_tiers(world)

    steps = _plan(world, capsys, monkeypatch, limits={"codex": None, "claudeTarget": {"runtime": "host"}})

    assert not [step for step in steps if step.endswith(":reserve")]
    assert all("nexgen orca quota" not in step["command"] for step in steps.values())
    assert "nexgen orca clean --check" in steps[CLEANUP]["command"]
    assert "claude has no plan in Orca's list" in steps[CLEANUP]["note"]
    assert world.calls().count(["account", "list", "--json"]) == 1


@pytest.mark.parametrize("agent, key", [("claude", "claude"), ("opencode", "opencodeGo")])
def test_an_agent_with_a_plan_keeps_the_check_and_the_twin(world, capsys, monkeypatch, agent, key):
    _write_tiers(world, TIERS.replace("agent: claude", f"agent: {agent}"))

    steps = _plan(world, capsys, monkeypatch, limits={key: None})

    assert f"nexgen orca quota {agent}" in steps[CLEANUP]["command"] and CLEANUP + ":reserve" in steps
    assert "no plan" not in steps[CLEANUP]["note"]


def test_a_sensitive_round_never_has_a_twin_nor_another_model(world):
    role = team_roles.load_team(team_roles.team_dir(Path(__file__).resolve().parents[2]))
    mail = next(r for r in role if r.id == "mail")
    entry = {"placement": "here", "exists": True, "adopted": None, "proposal": {"name": "Mail"}}
    state = team_plan.OrcaState(None, None, [{"name": "Mail", "agent": "claude"}])
    models = {"light": team_models.TierModel("free", "any", team_models.TierModel("codex", "spare-one"))}

    steps = team_automations.automation_steps([mail], [entry], state, set(), models, str.lower)

    assert len(steps) == 1
    assert _options(steps[0])["--precheck"] == "nexgen orca quota claude"
    assert "--model" not in steps[0]["command"] and "--agent" not in steps[0]["command"]


@pytest.mark.parametrize("text", [
    "tiers: [light]\n",
    "tiers:\n  tiny: {agent: claude, model: x}\n",
    "tiers:\n  light: {agent: 'claude; echo', model: x}\n",
    "tiers:\n  light: {agent: claude}\n",
    "tiers:\n  light: {agent: claude, model: x, price: 3}\n",
    "tiers: [unclosed\n",
])
def test_a_tier_file_that_cannot_be_used_is_one_step_and_the_checklist_stays(world, capsys, monkeypatch, text):
    _write_tiers(world, text)

    steps = _plan(world, capsys, monkeypatch)

    assert steps["team-models"]["status"] == "todo" and steps["team-models"]["note"]
    assert CLEANUP in steps


def test_the_shipped_example_of_the_tier_file_is_readable(world):
    shipped = Path(__file__).resolve().parents[1] / "mcp" / "team-models.yaml.example"
    _write_tiers(world, shipped.read_text(encoding="utf-8"))

    tiers = team_models.load(world.tmp_path / "vault")

    assert tiers["light"].reserve.agent != tiers["light"].agent
