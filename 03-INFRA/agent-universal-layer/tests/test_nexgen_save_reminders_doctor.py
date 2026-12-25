"""The doctor says whether the save reminders are on and which CLIs carry them."""
from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.report import Severity
from nexgen_core.runtimes import REGISTRY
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
    assert "are on" in outcomes["save_reminders.switch"].message and "40" in outcomes["save_reminders.switch"].message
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


def test_one_line_names_every_installed_cli_without_an_end_of_session_reminder(tmp_path, monkeypatch):
    home, vault = _home(tmp_path), tmp_path / "vault"
    monkeypatch.setattr("nexgen_core.runtimes.opencode.shutil.which", lambda name: f"/fake/{name}")
    monkeypatch.setattr(REGISTRY["openclaw"], "is_installed", lambda _home: True)
    monkeypatch.setattr(REGISTRY["dsh"], "is_installed", lambda _home: False)

    def line():
        found = [o for o in check_save_reminders(home, vault) if o.id == "save_reminders.session_end"]
        assert len(found) == 1 and found[0].severity is Severity.OK
        return found[0].message

    # Claude can carry the reminder but nothing registered it yet: it is uncovered too.
    assert "claude" in line() and "opencode" in line() and "openclaw" in line()
    ClaudeRuntime().install_save_reminders(home, HOOKS, ReminderSettings())
    assert "claude" not in line() and "opencode" in line() and "openclaw" in line()


def test_a_harness_profile_without_the_bridge_is_named_in_that_line(tmp_path, monkeypatch):
    home, vault = _home(tmp_path), tmp_path / "vault"
    monkeypatch.setattr(REGISTRY["openclaw"], "is_installed", lambda _home: False)
    monkeypatch.setattr(REGISTRY["dsh"], "is_installed", lambda _home: True)
    monkeypatch.setattr(
        "nexgen_core.runtimes.dsh_hooks.profile_states",
        lambda _home: [("desktop", True, True), ("web", False, False)],
    )
    ClaudeRuntime().install_save_reminders(home, HOOKS, ReminderSettings())

    message = next(o.message for o in check_save_reminders(home, vault) if o.id == "save_reminders.session_end")

    assert "dsh (web)" in message and "desktop" not in message


def test_an_antigravity_never_started_is_not_reported_as_missing_a_reminder(tmp_path, monkeypatch):
    """`agy` on PATH and never run: there is nowhere to register yet and nothing a person could do about it."""
    home, vault = _home(tmp_path), tmp_path / "vault"
    monkeypatch.setattr("nexgen_core.runtimes.antigravity.shutil.which", lambda name: f"/fake/{name}")

    assert "save_reminders.antigravity" not in {o.id for o in check_save_reminders(home, vault)}
    (home / ".gemini" / "antigravity-cli" / "conversations").mkdir(parents=True)
    assert "save_reminders.antigravity" in {o.id for o in check_save_reminders(home, vault)}
