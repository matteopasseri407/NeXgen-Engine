"""`nexgen orca quota`: the exit code an automation's precheck reads. No test calls the real Orca."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_orca_world  # noqa: E402
from fake_orca_world import _run  # noqa: E402

world = fake_orca_world.world  # the fixture, used by name


def _limits(**used):
    return {"claude": {"provider": "claude", "status": "ok",
                       **{window: {"usedPercent": percent} for window, percent in used.items()}}}


@pytest.mark.parametrize("used, plain, missing", [
    ({"session": 10, "weekly": 94.9}, 0, 1),
    ({"session": 10, "weekly": 95}, 1, 0),
    ({"session": 100}, 1, 0),
    ({"session": 1, "weekly": 1, "monthly": 99}, 1, 0),
])
def test_one_window_at_the_threshold_is_out_of_quota(world, capsys, used, plain, missing):
    world.set(limits=_limits(**used))
    assert _run(capsys, "orca", "quota", "claude")[0] == plain
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == missing


def test_the_threshold_can_be_moved(world, capsys):
    world.set(limits=_limits(session=60))
    assert _run(capsys, "orca", "quota", "claude", "--below", "50")[0] == 1


def test_json_gives_the_numbers_and_only_the_public_account_list_is_asked(world, capsys):
    world.set(limits=_limits(session=12, weekly=40))
    code, out = _run(capsys, "orca", "quota", "claude", "--json")
    answer = json.loads(out)
    assert code == 0
    assert answer["windows"] == {"session": 12.0, "weekly": 40.0}
    assert answer["known"] is True and answer["has_quota"] is True
    assert world.calls() == [["account", "list", "--json"]]


def test_opencode_is_read_under_the_name_orca_files_it(world, capsys):
    world.set(limits={"opencodeGo": {"session": {"usedPercent": 99}}})
    assert _run(capsys, "orca", "quota", "opencode")[0] == 1


@pytest.mark.parametrize("answers", [
    {},  # Orca does not answer
    {"limits": {}},  # the provider is not listed
    {"limits": {"claude": None}},
    {"limits": {"claude": {"session": None, "weekly": None, "status": "error"}}},
])
@pytest.mark.parametrize("extra, expected", [((), 0), (("--missing",), 1)])
def test_an_unknown_quota_starts_the_main_automation_and_not_the_reserve(world, capsys, answers, extra, expected):
    from nexgen_core.cli import main

    world.set(**answers)
    assert main(["orca", "quota", "claude", *extra]) == expected
    said = capsys.readouterr()
    assert said.out == ""
    assert "unknown" in said.err


def test_without_orca_the_main_automation_still_starts(world, capsys, monkeypatch):
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(world.tmp_path / "empty"))
    assert _run(capsys, "orca", "quota", "claude")[0] == 0


_PLANS = {"claude": {"session": {"usedPercent": 1}}, "opencodeGo": {"session": {"usedPercent": 99}}, "kimi": None,
          "minimaxApiKeyConfigured": False, "claudeTarget": {"runtime": "host"}, "inactiveClaudeAccounts": []}


@pytest.mark.parametrize("name", ["opencodeGo", "opencodego", "opencode-go", "OpenCode_Go", "opencode", "opencode2"])
def test_a_plan_is_found_however_its_name_is_spelled(world, capsys, name):
    world.set(limits=_PLANS)
    assert _run(capsys, "orca", "quota", name)[0] == 1


@pytest.mark.parametrize("name", ["opencodGo", "claudeTarget", "minimaxApiKeyConfigured", ""])
@pytest.mark.parametrize("extra", [(), ("--missing",), ("--json",)])
def test_a_name_orca_does_not_list_stops_the_automation_and_says_the_valid_ones(world, capsys, name, extra):
    from nexgen_core.cli import main

    world.set(limits=_PLANS)
    assert main(["orca", "quota", name, *extra]) == 2
    said = capsys.readouterr()
    assert "claude, kimi, opencode, opencode-go" in said.err
    assert "Target" not in said.err.split(":", 1)[1] and "Configured" not in said.err.split(":", 1)[1]
    if "--json" in extra:
        assert json.loads(said.out)["ok"] is False
    else:
        assert said.out == ""


def test_a_listed_plan_with_no_windows_stays_unknown(world, capsys):
    world.set(limits=_PLANS)
    assert _run(capsys, "orca", "quota", "kimi")[0] == 0
    assert _run(capsys, "orca", "quota", "kimi", "--missing")[0] == 1
