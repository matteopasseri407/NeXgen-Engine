"""A panel Orca keeps older than the one the engine ships is not a finished step.

After a release Orca can go on running the previous panel: installing it is a person's approval, so the
engine never does it, but `nexgen orca plan` and `nexgen doctor` have to say so with the command to run.
"""
# ruff: noqa: F811
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _run, world  # noqa: E402,F401 - the fixture is used by name

from nexgen_core.checks.orca_checks import check_orca  # noqa: E402 - fake_orca_world adds the path

PLUGIN = Path(__file__).resolve().parents[3] / "orca-plugin"
SHIPPED = json.loads((PLUGIN / "orca-plugin.json").read_text(encoding="utf-8"))["version"]
COMMAND = f"orca plugin install {PLUGIN.as_posix()}"


def _panel(capsys):
    _, out = _run(capsys, "orca", "plan", "--json")
    return next(step for step in json.loads(out)["steps"] if step["id"] == "panel")


def _doctor_line(world):
    outcomes = check_orca(world.tmp_path, world.tmp_path / "vault")
    return next((o for o in outcomes if o.id == "orca.panel"), None)


def test_an_older_panel_is_still_to_do_and_says_both_versions(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(plugins=[{"pluginKey": "local.nexgen", "version": "0.0.9"}])

    step = _panel(capsys)

    assert (step["status"], step["who"], step["command"]) == ("todo", "person", COMMAND)
    assert "0.0.9" in step["note"] and SHIPPED in step["note"]
    assert not [c for c in world.calls() if c[:2] == ["plugin", "install"]], "approval stays with the person"


@pytest.mark.parametrize("installed", [SHIPPED, "99.0.0", "not-a-version", None])
def test_a_panel_that_is_not_older_stays_done(world, capsys, monkeypatch, installed):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(plugins=[{"pluginKey": "local.nexgen", "version": installed}])

    assert _panel(capsys)["status"] == "done"


def test_the_doctor_warns_about_an_older_panel_with_the_command(world):
    world.set(plugins=[{"pluginKey": "local.nexgen", "version": "0.0.9"}])

    line = _doctor_line(world)

    assert line.severity.name == "WARN"
    assert "0.0.9" in line.message and SHIPPED in line.message and COMMAND in line.action
    assert not [c for c in world.calls() if c[:2] == ["plugin", "install"]]


def test_the_doctor_is_content_with_a_current_panel_and_silent_without_one(world):
    world.set(plugins=[{"pluginKey": "local.nexgen", "version": SHIPPED}])
    assert _doctor_line(world).severity.name == "OK"

    world.set(plugins=[{"pluginKey": "other.panel", "version": "0.0.1"}])
    assert _doctor_line(world) is None
