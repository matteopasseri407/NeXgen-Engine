"""A registered reminder whose script is missing or broken is a fault, not "registered".

Fake homes carrying exactly what a sync deploys; the doctor really runs the scripts with node.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.checks.save_reminder_probe import broken_scripts
from nexgen_core.report import Severity
from nexgen_core.runtimes import REGISTRY
from nexgen_core.save_reminders import ReminderSettings

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"


@pytest.fixture(autouse=True)
def _only_claude(monkeypatch, tmp_path):
    import nexgen_core.i18n as i18n

    i18n.set_language("en")
    for module in ("codex", "opencode", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda name: f"/fake/{name}")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    yield
    i18n.set_language(None)


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".gemini" / "config").mkdir(parents=True)
    (home / ".gemini" / "antigravity-cli").mkdir()
    (home / ".gemini" / "antigravity-cli" / "settings.json").write_text("{}", encoding="utf-8")
    (home / ".config" / "opencode").mkdir(parents=True)
    (home / ".config" / "opencode" / "opencode.json").write_text("{}", encoding="utf-8")
    return home


def _claude_line(home: Path, tmp_path: Path):
    return next(o for o in check_save_reminders(home, tmp_path / "vault") if o.id == "save_reminders.claude")


@pytest.mark.parametrize("cli", ["claude", "codex", "antigravity", "opencode"])
def test_what_a_sync_deploys_answers(tmp_path, cli):
    home = _home(tmp_path)
    runtime = REGISTRY[cli]
    runtime.install_save_reminders(home, HOOKS, ReminderSettings())

    assert broken_scripts(cli, runtime.reminder_dir(home)) == []


@pytest.mark.parametrize(("name", "damage"), [
    ("nexgen-save-reminder.mjs", "syntax"),
    ("nexgen-save-reminder.mjs", "gone"),
    ("nexgen-save-scan.mjs", "gone"),
    ("claude-vault-checkpoint.mjs", "syntax"),
    ("claude-vault-checkpoint.mjs", "gone"),
])
def test_a_broken_or_missing_script_is_a_fault_with_the_sync_remedy(tmp_path, name, damage):
    home = _home(tmp_path)
    REGISTRY["claude"].install_save_reminders(home, HOOKS, ReminderSettings())
    assert _claude_line(home, tmp_path).severity is Severity.OK
    target = home / ".claude" / name
    if damage == "gone":
        target.unlink()
    else:
        target.write_text("this is ( not javascript", encoding="utf-8")

    line = _claude_line(home, tmp_path)

    assert line.severity is Severity.BROKEN and "nexgen sync" in line.action
    expected = "nexgen-save-reminder.mjs" if name == "nexgen-save-scan.mjs" else name
    assert expected in line.message


def test_the_probe_changes_nothing(tmp_path):
    home = _home(tmp_path)
    REGISTRY["claude"].install_save_reminders(home, HOOKS, ReminderSettings())

    check_save_reminders(home, tmp_path / "vault")

    assert not (tmp_path / "state" / "save-reminder").exists()
    assert not (tmp_path / "state" / "unsaved-sessions").exists()
