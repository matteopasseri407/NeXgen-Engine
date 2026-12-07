"""`nexgen orca plan`, against a pretend Orca (see fake_orca_world.py)."""
# ruff: noqa: F811
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _bot, _run, world  # noqa: E402,F401 - the fixture is used by name


def _steps(out):
    return {s["id"]: s for s in json.loads(out)["steps"]}


def test_orca_plan_on_a_fresh_orca_lists_what_is_left(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    code, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert code == 0
    assert steps["orca"]["status"] == "done" and "1.4.292" in steps["orca"]["note"]
    assert steps["server-secrets"]["status"] == "not-applicable"
    assert steps["panel"]["status"] == "todo" and steps["panel"]["who"] == "person"
    assert steps["panel"]["command"].startswith("orca plugin install ")
    assert steps["team"] == {**steps["team"], "status": "todo", "who": "bot", "command": "nexgen team offer"}
    assert steps["machine-bot"]["command"] == "nexgen team offer --role machine"
    assert steps["automation:machine:weekly-health-check"]["command"].startswith("orca automations create --name ")
    assert steps["automation:machine:weekly-health-check"]["who"] == "bot"


def test_orca_plan_marks_done_what_orca_already_has(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=[_bot("coordinator"), _bot("developer"), _bot("machine@pc-1")],
              plugins=[{"pluginKey": "nexgen.panel", "name": "NeXgen"}],
              automations=[{"name": "Machine pc-1: Weekly health check"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    assert {k: v["status"] for k, v in _steps(out).items()} == {
        "orca": "done", "server-secrets": "not-applicable", "panel": "done", "team": "done",
        "machine-bot": "done", "automation:machine:weekly-health-check": "done"}


def test_orca_plan_on_linux_leaves_the_server_secrets_as_a_todo_with_a_note(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert steps["server-secrets"]["status"] == "todo" and steps["server-secrets"]["note"]
    assert steps["panel"]["status"] == "not-applicable"  # no screen here


def test_orca_plan_without_orca_says_so_and_does_not_fail(world, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    code, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert code == 0 and steps["orca"]["status"] == "todo" and steps["orca"]["who"] == "person"
    assert steps["team"]["status"] == "todo"
