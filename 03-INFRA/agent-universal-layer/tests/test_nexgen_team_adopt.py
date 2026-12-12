"""`nexgen team adopt`: a bot Orca already has covers a role here, against a pretend Orca."""
# ruff: noqa: F811
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _run, world  # noqa: E402,F401 - the fixture is used by name

from nexgen_core import team_adopted  # noqa: E402 - sys.path shim from the fake world

BOTS = [{"id": "bot-1", "name": "Builder", "specialty": "writes code"},
        {"id": "bot-2", "name": "Keeper", "specialty": "looks after the computer"},
        {"id": "bot-3", "name": "Twin", "specialty": "a"}, {"id": "bot-4", "name": "Twin", "specialty": "b"}]


def _json(capsys, *argv):
    code, out = _run(capsys, *argv)
    return code, json.loads(out)


def _statuses(capsys):
    _, plan = _json(capsys, "orca", "plan", "--json")
    return {s["id"]: s for s in plan["steps"]}


def test_adopted_bots_count_as_present_and_are_not_offered_again(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=BOTS)
    before = _statuses(capsys)
    assert before["team"]["status"] == before["machine-bot"]["status"] == "todo"
    assert "nexgen team offer --run" == before["team"]["command"]
    assert "nexgen team adopt --bot <name or id> --role coordinator|developer" in before["team"]["note"]
    assert before["machine-bot"]["command"] == "nexgen team adopt --bot Keeper --role machine"

    for bot, role in (("builder", "developer"), ("bot-1", "coordinator"), ("Keeper", "machine")):
        code, reply = _json(capsys, "team", "adopt", "--bot", bot, "--role", role, "--json")
        assert (code, reply["ok"], reply["changed"]) == (0, True, True)

    after = _statuses(capsys)
    assert (after["team"]["status"], after["machine-bot"]["status"]) == ("done", "done")
    assert "--bot Keeper" in after["automation:machine:weekly-health-check"]["command"]
    _, plan = _json(capsys, "team", "plan", "--json")
    assert {r["id"]: r["exists"] for r in plan["roles"]}["developer"] is True
    _, offers = _json(capsys, "team", "offer", "--run", "--json")
    assert {o["status"] for o in offers["offers"]} == {"exists"}
    assert world.creates() == []


def test_a_dry_run_writes_nothing_and_a_removal_forgets_only_the_record(world, capsys):
    world.set(bots=BOTS)

    _, reply = _json(capsys, "team", "adopt", "--bot", "Builder", "--role", "developer", "--dry-run", "--json")
    assert reply["changed"] is False and reply["dry_run"] is True
    assert not team_adopted.record_path().exists()

    _run(capsys, "team", "adopt", "--bot", "Builder", "--role", "developer")
    _, listed = _json(capsys, "team", "adopt", "--list", "--json")
    assert listed["adopted"] == [{"role": "developer", "id": "bot-1", "name": "Builder", "on_orca": True}]

    _, removed = _json(capsys, "team", "adopt", "--remove", "--role", "developer", "--json")
    assert removed["changed"] is True
    assert team_adopted.load() == {}
    assert all(call[:2] != ["bot", "create"] and call[:2] in (["--version"], ["bot", "list"]) for call in world.calls())


def test_a_bot_deleted_in_orca_stops_counting(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=BOTS)
    _run(capsys, "team", "adopt", "--bot", "Keeper", "--role", "machine")

    world.set(bots=[])

    assert _statuses(capsys)["machine-bot"]["status"] == "todo"
    _, listed = _json(capsys, "team", "adopt", "--list", "--json")
    assert listed["adopted"][0]["on_orca"] is False


def test_a_refusal_says_why_and_writes_nothing(world, capsys):
    world.set(bots=BOTS)

    for argv, word in ((("--bot", "Nobody", "--role", "developer"), "Nobody"),
                       (("--bot", "Twin", "--role", "developer"), "bot-3, bot-4"),
                       (("--bot", "Builder", "--role", "pilot"), "pilot"),
                       (("--role", "developer"), "bot")):
        code, reply = _json(capsys, "team", "adopt", *argv, "--json")
        assert code == 2 and reply["ok"] is False and word in reply["error"] and reply["remedy"]
    world.set(list_fails=True)
    code, reply = _json(capsys, "team", "adopt", "--bot", "Builder", "--role", "developer", "--json")
    assert code == 1 and reply["ok"] is False
    assert not team_adopted.record_path().exists()


def test_an_unreadable_record_stops_the_plan_instead_of_proposing_duplicates(world, capsys):
    world.set(bots=BOTS)
    path = team_adopted.record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")

    code, reply = _json(capsys, "orca", "plan", "--json")

    assert code == 1 and reply["ok"] is False and "team-adopted.json" in reply["error"]
