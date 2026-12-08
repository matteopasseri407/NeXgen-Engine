"""The doctor names the Orca bots whose agent gets no save reminder at the end of a turn, and only then.

Orca is faked at `read_orca`, which is the public `orca bot list --json`; no Orca is run.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from nexgen_core import i18n, team_plan
from nexgen_core.checks import bot_reminder_checks
from nexgen_core.report import Severity

BOTS = [
    {"name": "Writer", "agent": "claude"},
    {"name": "Runner", "agent": "opencode2"},
    {"name": "Other", "agent": "some-agent"},
]


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _check(tmp_path: Path, monkeypatch, bots, bare: list[str]):
    monkeypatch.setattr(bot_reminder_checks, "without_end_reminder", lambda home: bare)
    monkeypatch.setattr(team_plan, "read_orca", lambda: team_plan.OrcaState("orca", "1.0.0", bots))
    return bot_reminder_checks.check_bot_reminders(tmp_path, tmp_path / "vault")


def test_one_warning_names_each_bot_left_out(tmp_path, monkeypatch):
    outcome = _check(tmp_path, monkeypatch, BOTS, ["opencode"])
    assert outcome.severity is Severity.WARN
    assert "Runner (opencode2), Other (some-agent)" in outcome.message and "Writer" not in outcome.message


def test_silent_when_every_bot_is_covered_or_orca_does_not_answer(tmp_path, monkeypatch):
    assert _check(tmp_path, monkeypatch, BOTS[:2], ["openclaw"]) is None
    assert _check(tmp_path, monkeypatch, None, ["claude"]) is None


def test_silent_when_the_reminders_are_off(tmp_path, monkeypatch):
    manifest = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("save_reminders: false\n", encoding="utf-8")
    assert _check(tmp_path, monkeypatch, BOTS, ["claude"]) is None


@pytest.mark.parametrize("where", ["server", "client", "computer", "onClient", "on"])
def test_a_bot_of_another_computer_is_not_judged_here(tmp_path, monkeypatch, where):
    away = {"name": "Away", "agent": "some-agent", where: {"name": "other-computer"}}
    assert _check(tmp_path, monkeypatch, [away], []) is None
    assert "Away" not in _check(tmp_path, monkeypatch, [away, BOTS[2]], []).message
