"""The doctor says whether the save reminders are on and which CLIs carry them."""
from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.report import Severity
from nexgen_core.runtimes.claude import ClaudeRuntime
from nexgen_core.save_reminders import ReminderSettings

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"


@pytest.fixture(autouse=True)
def _english():
    import nexgen_core.i18n as i18n

    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture(autouse=True)
def _only_claude(monkeypatch):
    for module in ("codex", "opencode", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda name: f"/fake/{name}")


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    return home


def _manifest(vault: Path, text: str) -> None:
    path = vault / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")


def test_on_by_default_and_a_cli_without_the_registration_is_named(tmp_path):
    home, vault = _home(tmp_path), tmp_path / "vault"
    outcomes = {o.id: o for o in check_save_reminders(home, vault)}
    assert outcomes["save_reminders.switch"].severity is Severity.OK
    assert "are on" in outcomes["save_reminders.switch"].message and "15" in outcomes["save_reminders.switch"].message
    assert outcomes["save_reminders.claude"].severity is Severity.WARN
    assert "SessionStart" in outcomes["save_reminders.claude"].message and "nexgen sync" in outcomes["save_reminders.claude"].action


def test_registered_means_ok(tmp_path):
    home, vault = _home(tmp_path), tmp_path / "vault"
    ClaudeRuntime().install_save_reminders(home, HOOKS, ReminderSettings())
    outcomes = {o.id: o for o in check_save_reminders(home, vault)}
    assert outcomes["save_reminders.claude"].severity is Severity.OK


def test_switched_off_says_so_and_asks_for_nothing_else(tmp_path):
    home, vault = _home(tmp_path), tmp_path / "vault"
    _manifest(vault, "save_reminders: false\n")
    outcomes = check_save_reminders(home, vault)
    assert [o.id for o in outcomes] == ["save_reminders.switch"]
    assert "are off" in outcomes[0].message


def test_the_doctor_runs_it():
    import nexgen_core.doctor as doctor

    assert "check_save_reminders" in Path(doctor.__file__).read_text(encoding="utf-8")
