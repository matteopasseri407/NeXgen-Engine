"""The engine registers the save reminders for Claude Code, and one setting turns all of them off.

A fake home with a settings.json that already holds another tool's hooks: ours are appended, theirs keep
their bytes and their positions, a second run changes nothing, and the switch takes back only what is ours.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.runtimes import apply_all
from nexgen_core.runtimes.claude import ClaudeRuntime
from nexgen_core.save_reminders import ReminderSettings, read_settings

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"
ON = ReminderSettings(enabled=True, threshold=15)
OFF = ReminderSettings(enabled=False, threshold=15, cleanup=False)

#: Another program's hooks on the very events we use.
FOREIGN = {
    "SessionStart": [{"hooks": [{"type": "command", "command": "node theirs-start.mjs"}]}],
    "PreCompact": [{"hooks": [{"type": "command", "command": "node theirs-compact.mjs"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "node theirs-stop.mjs", "timeout": 30}]},
             {"hooks": [{"type": "command", "command": "node theirs-stop-2.mjs"}]}],
    "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "node theirs-pre.mjs"}]}],
}


@pytest.fixture(autouse=True)
def _no_ambient_binaries(monkeypatch):
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda *_a, **_k: None)


def _home(tmp_path: Path, hooks: dict | None = None) -> tuple[Path, Path]:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    path = home / ".claude" / "settings.json"
    path.write_text(json.dumps({"model": "x", "hooks": hooks if hooks is not None else FOREIGN}, indent=2), encoding="utf-8")
    return home, path


def _hooks(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["hooks"]


def _commands(groups: list) -> list[str]:
    return [h["command"] for g in groups for h in g["hooks"]]


def test_the_checkpoint_and_both_reminders_are_appended_after_every_foreign_hook(tmp_path):
    home, path = _home(tmp_path)
    claude = home / ".claude"

    action = ClaudeRuntime().install_save_reminders(home, HOOKS, ON)

    hooks = _hooks(path)
    for event, theirs in FOREIGN.items():
        assert hooks[event][: len(theirs)] == theirs  # same bytes, same positions
    assert hooks["PreToolUse"] == FOREIGN["PreToolUse"]
    assert _commands(hooks["SessionStart"])[-1] == f'node "{claude / "claude-vault-checkpoint.mjs"}"'
    before = f'node "{claude / "nexgen-save-reminder.mjs"}" claude precompact'
    assert _commands(hooks["PreCompact"])[-1] == before and len(hooks["PreCompact"]) == 2
    assert _commands(hooks["Stop"])[-1] == f'node "{claude / "nexgen-save-reminder.mjs"}" claude stop'
    assert len(hooks["Stop"]) == 3 and len(hooks["SessionStart"]) == 2
    assert (claude / "vault-briefing.txt").is_file() and (claude / "claude-vault-checkpoint.mjs").is_file()
    sidecar = json.loads((claude / "nexgen-save-reminder.config.json").read_text(encoding="utf-8"))
    assert sidecar["enabled"] is True and sidecar["threshold"] == 15 and sidecar["stateDir"]
    assert "registered" in action
    assert set(ClaudeRuntime().save_reminder_events(home)) == {
        "SessionStart", "PreCompact", "Stop"}


def test_what_older_engines_left_before_a_summary_is_taken_back_and_only_that(tmp_path):
    claude = tmp_path / "home" / ".claude"
    old = [
        *FOREIGN["PreCompact"],
        {"hooks": [{"type": "command", "command": f'node "{claude / "claude-vault-checkpoint.mjs"}"'}]},
        {"hooks": [{"type": "command", "command": f'node "{claude / "nexgen-save-reminder.mjs"}" claude precompact'}]},
    ]
    home, path = _home(tmp_path, {**FOREIGN, "PreCompact": old})

    ClaudeRuntime().install_save_reminders(home, HOOKS, ON)

    kept = _hooks(path)["PreCompact"]  # the briefing leaves, the mark stays
    assert kept[:-1] == FOREIGN["PreCompact"] and _commands(kept[-1:]) == _commands(old[-1:])
    assert ClaudeRuntime().install_save_reminders(home, HOOKS, ON) is None


def test_a_second_render_changes_nothing(tmp_path):
    home, path = _home(tmp_path)
    rt = ClaudeRuntime()
    rt.install_save_reminders(home, HOOKS, ON)
    first = path.read_bytes()

    assert rt.install_save_reminders(home, HOOKS, ON) is None
    assert path.read_bytes() == first


def test_a_changed_threshold_reaches_the_sidecar_without_touching_settings(tmp_path):
    home, path = _home(tmp_path)
    rt = ClaudeRuntime()
    rt.install_save_reminders(home, HOOKS, ON)
    first = path.read_bytes()

    action = rt.install_save_reminders(home, HOOKS, ReminderSettings(enabled=True, threshold=40))

    assert action is not None and path.read_bytes() == first
    sidecar = json.loads((home / ".claude" / "nexgen-save-reminder.config.json").read_text(encoding="utf-8"))
    assert sidecar["threshold"] == 40


def test_the_switch_takes_back_only_what_is_ours(tmp_path):
    home, path = _home(tmp_path)
    rt = ClaudeRuntime()
    rt.install_save_reminders(home, HOOKS, ON)

    action = rt.install_save_reminders(home, HOOKS, OFF)

    assert _hooks(path) == FOREIGN
    assert not (home / ".claude" / "nexgen-save-reminder.mjs").exists()
    assert not (home / ".claude" / "nexgen-save-reminder.config.json").exists()
    assert "removed" in action and rt.save_reminder_events(home) == ()
    assert rt.install_save_reminders(home, HOOKS, OFF) is None


def test_an_old_next_prompt_reminder_is_removed_without_touching_foreign_hooks(tmp_path):
    home, path = _home(tmp_path)
    data = _hooks(path)
    old = f'node "{home / ".claude" / "nexgen-save-reminder.mjs"}" claude promptsubmit'
    data["UserPromptSubmit"] = [{"hooks": [{"type": "command", "command": "user-hook"}]},
                                {"hooks": [{"type": "command", "command": old}]}]
    path.write_text(json.dumps({"hooks": data}), encoding="utf-8")

    ClaudeRuntime().install_save_reminders(home, HOOKS, ON)

    assert _commands(_hooks(path)["UserPromptSubmit"]) == ["user-hook"]


def test_no_settings_file_means_claude_never_ran_here(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    assert ClaudeRuntime().install_save_reminders(home, HOOKS, ON) is None
    assert not (home / ".claude" / "settings.json").exists()


def test_the_guardrail_and_the_reminders_do_not_disturb_each_other(tmp_path):
    home, path = _home(tmp_path)
    body = tmp_path / "guardrail-catastrophic.mjs"
    body.write_text("// policy\n", encoding="utf-8")
    rt = ClaudeRuntime()

    rt.install_guardrail(home, body, HOOKS)
    rt.install_save_reminders(home, HOOKS, ON)
    first = path.read_bytes()

    assert rt.install_guardrail(home, body, HOOKS) is None
    assert rt.install_save_reminders(home, HOOKS, ON) is None
    assert path.read_bytes() == first
    assert len(_hooks(path)["PreToolUse"]) == 2


def test_the_cycle_registers_the_reminders_without_any_guardrail_body(tmp_path, monkeypatch):
    home, path = _home(tmp_path)
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda name: f"/fake/{name}")
    monkeypatch.setattr("nexgen_core.runtimes.codex.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.opencode.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.antigravity.shutil.which", lambda *_a, **_k: None)

    actions = apply_all(home=home, engine_hooks_dir=HOOKS, reminders=ON)

    assert any("claude" in a and "reminder" in a for a in actions)
    assert "Stop" in _hooks(path)
    assert apply_all(home=home, engine_hooks_dir=HOOKS, reminders=ON) == []


def test_the_manifest_key_is_the_one_switch_and_the_threshold_is_configurable(tmp_path):
    manifest = tmp_path / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    assert read_settings(tmp_path) == ReminderSettings()  # no manifest: on, 40 tool calls
    manifest.parent.mkdir(parents=True)
    manifest.write_text("save_reminders: false\nsave_reminder_tool_calls: 30\n", encoding="utf-8")
    assert read_settings(tmp_path) == ReminderSettings(enabled=False, threshold=30)
    manifest.write_text("save_reminder_tool_calls: banana\nhooks: []\n", encoding="utf-8")
    assert read_settings(tmp_path) == ReminderSettings()
    manifest.write_text(": not yaml : [", encoding="utf-8")
    assert read_settings(tmp_path) == ReminderSettings()


def _never_configured(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """Claude Code installed, and the person never changed a setting: there is no settings.json yet."""
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda name: f"/fake/{name}")
    home = tmp_path / "home"
    home.mkdir()
    return home, home / ".claude" / "settings.json"


@pytest.mark.parametrize("first", ["reminders", "guardrail"])
def test_an_installed_claude_without_a_settings_file_gets_one_with_only_our_hooks(tmp_path, monkeypatch, first):
    home, path = _never_configured(tmp_path, monkeypatch)
    body = tmp_path / "guardrail-catastrophic.mjs"
    body.write_text("// policy\n", encoding="utf-8")
    rt = ClaudeRuntime()

    if first == "guardrail":
        rt.install_guardrail(home, body, HOOKS)
        assert list(_hooks(path)) == ["PreToolUse"]
    rt.install_save_reminders(home, HOOKS, ON)

    assert list(json.loads(path.read_text(encoding="utf-8"))) == ["hooks"]  # no permission mode, nothing else
    assert set(rt.save_reminder_events(home)) == {"SessionStart", "PreCompact", "Stop"}


def test_the_file_we_created_does_not_say_claude_is_installed_once_it_is_gone(tmp_path, monkeypatch):
    home, path = _never_configured(tmp_path, monkeypatch)
    rt = ClaudeRuntime()
    rt.install_save_reminders(home, HOOKS, ON)
    assert path.is_file() and rt.is_installed(home)

    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda *_a, **_k: None)

    assert not rt.is_installed(home)
    path.write_text(json.dumps({"theme": "dark", "hooks": _hooks(path)}), encoding="utf-8")
    assert rt.is_installed(home)


def test_the_switch_off_creates_no_settings_file(tmp_path, monkeypatch):
    home, path = _never_configured(tmp_path, monkeypatch)

    ClaudeRuntime().install_save_reminders(home, HOOKS, OFF)

    assert not path.exists()
