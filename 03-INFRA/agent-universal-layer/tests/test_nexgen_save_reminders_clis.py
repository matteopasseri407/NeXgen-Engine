"""Codex, Antigravity and OpenCode carry the save reminders the way their own files allow.

A fake home per CLI. Codex consents by the position of a hook, so Orca's hooks in the same file must not
move: appended last, positions unchanged, a second render identical. Antigravity has no compaction event.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.runtimes.antigravity import AntigravityRuntime
from nexgen_core.runtimes.codex import CodexRuntime
from nexgen_core.runtimes.opencode import OpenCodeRuntime
from nexgen_core.save_reminders import ReminderSettings, hook_texts

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"
ON = ReminderSettings(enabled=True, threshold=15)
OFF = ReminderSettings(enabled=False, threshold=15, cleanup=False)
NODE = shutil.which("node") or "node"

#: Two hooks of another program (Orca) already in the file, on events we also use.
ORCA = {"hooks": {
    "PreToolUse": [
        {"hooks": [{"type": "command", "command": "node orca-hook.mjs pre", "timeout": 5}]},
        {"matcher": "Bash", "hooks": [{"type": "command", "command": "node orca-hook.mjs pre2"}]},
    ],
    "Stop": [{"hooks": [{"type": "command", "command": "node orca-hook.mjs stop"}]},
             {"hooks": [{"type": "command", "command": "node orca-hook.mjs stop2"}]}],
    "PreCompact": [{"hooks": [{"type": "command", "command": "node orca-hook.mjs compact"}]}],
}}


@pytest.fixture(autouse=True)
def _no_ambient_binaries(monkeypatch):
    for module in ("claude", "codex", "opencode", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)


def _codex_home(tmp_path: Path, hooks: dict | None = ORCA) -> tuple[Path, Path]:
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    path = home / ".codex" / "hooks.json"
    if hooks is not None:
        path.write_text(json.dumps(hooks, indent=2), encoding="utf-8")
    return home, path


def test_codex_appends_after_orca_and_a_second_render_changes_nothing(tmp_path):
    home, path = _codex_home(tmp_path)
    rt = CodexRuntime()

    action = rt.install_save_reminders(home, HOOKS, ON)

    hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
    for event, theirs in ORCA["hooks"].items():
        assert hooks[event][: len(theirs)] == theirs  # same bytes, same positions
    script = home / ".codex" / "nexgen-save-reminder.mjs"
    assert hooks["Stop"][2]["hooks"][0]["command"] == f'node "{script}" codex stop'
    assert hooks["PreCompact"][1]["hooks"][0]["command"] == f'node "{script}" codex precompact'
    assert "/hooks" in action
    assert set(rt.save_reminder_events(home)) == {"PreCompact", "Stop"}
    first = path.read_bytes()
    assert rt.install_save_reminders(home, HOOKS, ON) is None
    assert path.read_bytes() == first


def test_the_whole_codex_render_leaves_orcas_slots_alone_and_settles(tmp_path):
    """Guardrail first, reminders second, twice: the two Orca hooks never leave slots 0 and 1."""
    home, path = _codex_home(tmp_path)
    body = tmp_path / "guardrail-catastrophic.mjs"
    body.write_text("// policy\n", encoding="utf-8")
    rt = CodexRuntime()

    def render():
        return [rt.install_guardrail(home, body, HOOKS), rt.install_save_reminders(home, HOOKS, ON)]

    assert all(render())
    first = path.read_bytes()
    hooks = json.loads(first)["hooks"]
    assert hooks["PreToolUse"][:2] == ORCA["hooks"]["PreToolUse"]
    assert render() == [None, None]
    assert path.read_bytes() == first


def test_codex_without_a_hook_file_gets_one_and_without_other_events_stays_clean(tmp_path):
    home, path = _codex_home(tmp_path, hooks=None)
    CodexRuntime().install_save_reminders(home, HOOKS, ON)
    assert set(json.loads(path.read_text(encoding="utf-8"))["hooks"]) == {"PreCompact", "Stop"}


def test_the_codex_switch_takes_back_only_our_handlers(tmp_path):
    home, path = _codex_home(tmp_path)
    rt = CodexRuntime()
    rt.install_save_reminders(home, HOOKS, ON)

    action = rt.install_save_reminders(home, HOOKS, OFF)

    assert json.loads(path.read_text(encoding="utf-8")) == ORCA
    assert not (home / ".codex" / "nexgen-save-reminder.mjs").exists() and "removed" in action
    assert rt.install_save_reminders(home, HOOKS, OFF) is None


def test_a_codex_hook_file_that_is_not_json_is_refused_not_replaced(tmp_path):
    from nexgen_core.runtimes.base import GuardrailError

    home, path = _codex_home(tmp_path, hooks=None)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(GuardrailError):
        CodexRuntime().install_save_reminders(home, HOOKS, ON)
    assert path.read_text(encoding="utf-8") == "{not json"


# ------------------------------------------------------------------ Antigravity


def _agy_home(tmp_path: Path, hooks: dict | None) -> tuple[Path, Path]:
    home = tmp_path / "home"
    config = home / ".gemini" / "config"
    config.mkdir(parents=True)
    (home / ".gemini" / "antigravity-cli").mkdir(parents=True)
    (home / ".gemini" / "antigravity-cli" / "settings.json").write_text("{}", encoding="utf-8")
    path = config / "hooks.json"
    if hooks is not None:
        path.write_text(json.dumps(hooks, indent=2), encoding="utf-8")
    return home, path


def test_antigravity_gets_a_stop_hook_under_its_own_key_and_nothing_for_compaction(tmp_path):
    theirs = {"someone-else": {"enabled": True, "Stop": [{"type": "command", "command": "node x.mjs"}]}}
    home, path = _agy_home(tmp_path, theirs)
    rt = AntigravityRuntime()

    action = rt.install_save_reminders(home, HOOKS, ON)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["someone-else"] == theirs["someone-else"] and list(written)[0] == "someone-else"
    entry = written["nexgen-save-reminder"]
    assert set(entry) == {"enabled", "SessionStart", "Stop"}  # no PreCompact: Antigravity has no such event
    assert "hooks" not in entry["SessionStart"][0]
    assert entry["SessionStart"][0]["command"] == "node claude-vault-checkpoint.mjs antigravity"
    assert "hooks" not in entry["Stop"][0]
    assert entry["Stop"][0]["command"] == "node nexgen-save-reminder.mjs antigravity stop"
    assert (path.parent / "nexgen-save-reminder.mjs").is_file() and "registered" in action
    assert (path.parent / "claude-vault-checkpoint.mjs").is_file() and (path.parent / "vault-briefing.txt").is_file()
    assert rt.save_reminder_events(home) == ("SessionStart", "Stop")
    first = path.read_bytes()
    assert rt.install_save_reminders(home, HOOKS, ON) is None and path.read_bytes() == first

    assert "removed" in rt.install_save_reminders(home, HOOKS, OFF)
    assert json.loads(path.read_text(encoding="utf-8")) == theirs
    assert not (path.parent / "nexgen-save-reminder.mjs").exists()
    assert not (path.parent / "claude-vault-checkpoint.mjs").exists()
    assert not (path.parent / "vault-briefing.txt").exists()


def test_antigravity_session_start_checkpoint_emits_inject_steps_without_source(tmp_path):
    home, path = _agy_home(tmp_path, None)
    AntigravityRuntime().install_save_reminders(home, HOOKS, ON)
    script = path.parent / "claude-vault-checkpoint.mjs"
    payload = json.dumps({"hookEventName": "SessionStart", "conversationId": "c1"})

    agy_out = subprocess.run(
        [NODE, str(script), "antigravity"], input=payload, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert agy_out.returncode == 0, agy_out.stderr
    injected = json.loads(agy_out.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert injected == hook_texts()["briefing"]

    claude_out = subprocess.run(
        [NODE, str(script)], input=payload, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert claude_out.returncode == 0 and claude_out.stdout == ""


def test_antigravity_rejects_grouped_stop_shape_as_unregistered(tmp_path):
    grouped = {"nexgen-save-reminder": {"enabled": True, "Stop": [{"hooks": [{"type": "command", "command": "node nexgen-save-reminder.mjs antigravity stop"}]}]}}
    home, _path = _agy_home(tmp_path, grouped)
    assert AntigravityRuntime().save_reminder_events(home) == ()


def test_antigravity_that_never_ran_here_gets_nothing(tmp_path):
    home = tmp_path / "home"
    (home / ".gemini" / "config").mkdir(parents=True)
    assert AntigravityRuntime().install_save_reminders(home, HOOKS, ON) is None
    assert not (home / ".gemini" / "config" / "hooks.json").exists()


# ------------------------------------------------------------------ OpenCode


def _opencode_home(tmp_path: Path) -> tuple[Path, Path]:
    home = tmp_path / "home"
    config = home / ".config" / "opencode" / "opencode.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}", encoding="utf-8")
    return home, config.parent / "plugins" / "nexgen-save-reminder"


def test_opencode_gets_a_plugin_directory_for_compaction_and_the_switch_removes_it(tmp_path):
    home, plugin = _opencode_home(tmp_path)
    rt = OpenCodeRuntime()

    action = rt.install_save_reminders(home, HOOKS, ON)

    assert (plugin / "index.mjs").read_bytes() == (HOOKS / "opencode-save-reminder-plugin.mjs").read_bytes()
    assert json.loads((plugin / "nexgen-save-reminder.config.json").read_text(encoding="utf-8"))["enabled"] is True
    assert "plugin" in action and rt.save_reminder_events(home) == ("compaction", "Stop")
    assert rt.install_save_reminders(home, HOOKS, ON) is None

    assert "removed" in rt.install_save_reminders(home, HOOKS, OFF)
    assert not plugin.exists() and rt.save_reminder_events(home) == ()
    assert rt.install_save_reminders(home, HOOKS, OFF) is None


def test_opencode_never_launched_gets_no_plugin(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    assert OpenCodeRuntime().install_save_reminders(home, HOOKS, ON) is None


def _compact(plugin: Path, payload: str, enabled: bool = True) -> str:
    """Run the deployed plugin's compaction hook against a fake `ctx`; return the payload afterwards."""
    sidecar = json.dumps({"enabled": enabled, "texts": hook_texts()})
    (plugin / "nexgen-save-reminder.config.json").write_text(sidecar, encoding="utf-8")
    script = (
        "const mod = await import(process.argv[1]);\n"
        "let hook;\n"
        "await mod.default.setup({ session: { hook: async (name, fn) => { hook = [name, fn]; } } });\n"
        "const payload = JSON.parse(process.argv[2]);\n"
        "await hook[1](payload, payload);\n"
        "console.log(JSON.stringify({ name: hook[0], payload }));\n"
    )
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script, (plugin / "index.mjs").as_uri(), payload],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert result["name"] == "compaction"
    return json.dumps(result["payload"])


def test_the_opencode_plugin_adds_one_line_to_the_compaction_and_nothing_when_off(tmp_path):
    home, plugin = _opencode_home(tmp_path)
    OpenCodeRuntime().install_save_reminders(home, HOOKS, ON)

    assert hook_texts()["summary"] in _compact(plugin, '{"context": []}')
    assert hook_texts()["summary"] in _compact(plugin, '{"prompt": "summarize"}')
    assert _compact(plugin, '{"context": []}', enabled=False) == '{"context": []}'
    assert _compact(plugin, '{"other": 1}') == '{"other": 1}'  # a payload it cannot take stays as it was


def test_the_opencode_plugin_appends_a_system_part_on_v2_compaction_event(tmp_path):
    home, plugin = _opencode_home(tmp_path)
    OpenCodeRuntime().install_save_reminders(home, HOOKS, ON)
    script = (
        "const mod = await import(process.argv[1]);\n"
        "let hook;\n"
        "await mod.default.setup({ session: { hook: async (name, fn) => { hook = [name, fn]; } } });\n"
        "const event = JSON.parse(process.argv[2]);\n"
        "await hook[1](event);\n"
        "console.log(JSON.stringify(event));\n"
    )
    payload = json.dumps({
        "sessionID": "ses_1",
        "system": [{"type": "text", "text": "base"}],
        "messages": [],
        "options": {},
        "tools": {},
    })
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script, (plugin / "index.mjs").as_uri(), payload],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    system = json.loads(done.stdout)["system"]
    assert len(system) == 2
    assert system[1]["type"] == "text"
    assert system[1]["text"] == hook_texts()["summary"]  # the list the summary itself must carry

    (plugin / "nexgen-save-reminder.config.json").write_text(json.dumps({"enabled": False}), encoding="utf-8")
    off = subprocess.run(
        [NODE, "--input-type=module", "-e", script, (plugin / "index.mjs").as_uri(), payload],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert off.returncode == 0, off.stderr
    assert len(json.loads(off.stdout)["system"]) == 1


def test_antigravity_that_ran_without_changing_a_setting_gets_the_reminder(tmp_path):
    home = tmp_path / "home"
    state = home / ".gemini" / "antigravity-cli"
    state.mkdir(parents=True)
    (state / "history.jsonl").write_text("{}\n", encoding="utf-8")

    AntigravityRuntime().install_save_reminders(home, HOOKS, ON)

    assert set(AntigravityRuntime().save_reminder_events(home)) == {"SessionStart", "Stop"}
