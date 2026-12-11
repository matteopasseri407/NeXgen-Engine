"""The save reminder: one sentence to the model, once, only when work cost something and nothing was saved.

Fake transcripts and a fake state folder; the hook is the real script run by node. It must never
stop a CLI: every abnormal input ends in silence and exit 0.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from nexgen_core.processes import no_window_kwargs
from nexgen_core.save_reminders import ReminderSettings, config_text, hook_texts

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
SCRIPT = HOOKS / "nexgen-save-reminder.mjs"
NODE = shutil.which("node") or "node"

CLAUDE_CALL = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]}})
CODEX_CALL = json.dumps({"type": "response_item", "payload": {"type": "function_call", "name": "shell", "arguments": "{}"}})
CLAUDE_WRITE = json.dumps({"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "mcp__vault-library__append_note", "input": {"path": "x.md"}}]}})
CODEX_WRITE = json.dumps({"type": "response_item", "payload": {
    "type": "function_call", "name": "mcp__vault-library__update_section", "arguments": "{}"}})
#: Mentioned in conversation or listed as available: neither is a write.
MENTION = json.dumps({"type": "user", "message": {"content": "please use vault-library create_note later"}})
AVAILABLE = json.dumps({"type": "attachment", "tools": ["mcp__vault-library__append_note"]})


@pytest.fixture
def setup(tmp_path: Path):
    """A deployed hook with its sidecar, and a state folder of its own."""
    deployed = tmp_path / "cli"
    deployed.mkdir()
    shutil.copyfile(SCRIPT, deployed / SCRIPT.name)
    for name in ("nexgen-save-scan.mjs", "nexgen-save-session.mjs", "nexgen-save-ledger.mjs",
                 "nexgen-save-due.mjs", "nexgen-save-resume.mjs"):
        shutil.copyfile(HOOKS / name, deployed / name)
    state = tmp_path / "state"

    def write_config(**over) -> None:
        config = {"enabled": True, "threshold": 15, "stateDir": str(state), "texts": hook_texts(), **over}
        (deployed / "nexgen-save-reminder.config.json").write_text(json.dumps(config), encoding="utf-8")

    write_config()
    return deployed, state, write_config


def _transcript(tmp_path: Path, lines: list[str], name: str = "t.jsonl") -> Path:
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run(deployed: Path, cli: str, event: str, payload: dict | str, *, worker_env: str = ""):
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    env = os.environ.copy()
    env.pop("ORCA_STRUCTURED_SESSION", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    if worker_env:
        env[worker_env] = "synthetic-session"
    done = subprocess.run(
        [NODE, str(deployed / SCRIPT.name), cli, event], input=stdin, capture_output=True,
        text=True, encoding="utf-8", timeout=60, check=False, env=env, **no_window_kwargs(),
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_work_and_no_vault_write_asks_once_in_one_sentence(setup, tmp_path):
    deployed, _state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    out = _run(deployed, "claude", "stop", {"session_id": "s1", "transcript_path": str(path)})
    answer = json.loads(out)
    assert answer["decision"] == "block"
    assert answer["reason"] == hook_texts()["stop"]


def test_one_vault_write_keeps_it_silent(setup, tmp_path):
    deployed, _state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 20 + [CLAUDE_WRITE])
    assert _run(deployed, "claude", "stop", {"session_id": "s1", "transcript_path": str(path)}) == ""


def test_a_mention_or_a_tool_list_is_not_a_write(setup, tmp_path):
    deployed, _state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15 + [MENTION, AVAILABLE])
    assert _run(deployed, "claude", "stop", {"session_id": "s1", "transcript_path": str(path)}) != ""


def test_the_second_stop_of_a_session_is_silent(setup, tmp_path):
    deployed, state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    payload = {"session_id": "s1", "transcript_path": str(path)}
    assert _run(deployed, "claude", "stop", payload) != ""
    assert _run(deployed, "claude", "stop", payload) == ""
    assert [p.name for p in (state / "save-reminder").iterdir()] == ["claude-s1"]
    # another session is its own
    assert _run(deployed, "claude", "stop", {**payload, "session_id": "s2"}) != ""


def test_a_session_that_goes_on_unsaved_is_asked_again_every_forty_calls_four_times_in_all(setup, tmp_path):
    deployed, state, _cfg = setup

    def stop(calls: int) -> bool:
        path = _transcript(tmp_path, [CLAUDE_CALL] * calls)
        return _run(deployed, "claude", "stop", {"session_id": "long", "transcript_path": str(path)}) != ""

    assert stop(15) is True
    assert stop(54) is False
    assert stop(55) is True
    assert stop(94) is False
    assert [stop(95), stop(135)] == [True, True]
    assert stop(500) is False  # four reminders are the most a session gets
    mark = json.loads((state / "save-reminder" / "claude-long").read_text(encoding="utf-8"))
    assert mark == {"warned": 4, "calls": 135}


def test_the_empty_mark_of_an_older_engine_counts_as_the_first_reminder(setup, tmp_path):
    deployed, state, _cfg = setup
    (state / "save-reminder").mkdir(parents=True)
    (state / "save-reminder" / "claude-old").write_text("", encoding="utf-8")
    payload = {"session_id": "old", "transcript_path": str(_transcript(tmp_path, [CLAUDE_CALL] * 40))}
    assert _run(deployed, "claude", "stop", payload) == ""
    payload["transcript_path"] = str(_transcript(tmp_path, [CLAUDE_CALL] * 80))
    assert _run(deployed, "claude", "stop", payload) != ""


def test_below_the_threshold_is_silent_and_the_threshold_is_configurable(setup, tmp_path):
    deployed, _state, cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 4)
    payload = {"session_id": "s1", "transcript_path": str(path)}
    assert _run(deployed, "claude", "stop", payload) == ""
    cfg(threshold=3)
    assert _run(deployed, "claude", "stop", payload) != ""


@pytest.mark.parametrize("payload", [
    {"session_id": "s1"},
    {"session_id": "s1", "transcript_path": "does-not-exist.jsonl"},
    {"session_id": "s1", "transcript_path": 7},
    "not json at all",
    "",
])
def test_no_transcript_or_an_unreadable_one_is_silent(setup, payload):
    deployed, _state, _cfg = setup
    assert _run(deployed, "claude", "stop", payload) == ""


def test_the_sidecar_the_engine_writes_asks_at_forty_and_again_at_eighty(setup, tmp_path):
    """The threshold the engine writes and the hook's own default are one rule: 40 calls, then every 40."""
    deployed, state, _cfg = setup
    (deployed / "nexgen-save-reminder.config.json").write_text(
        config_text(ReminderSettings(), state), encoding="utf-8")

    def stop(calls: int) -> bool:
        path = _transcript(tmp_path, [CLAUDE_CALL] * calls)
        return _run(deployed, "claude", "stop", {"session_id": "d", "transcript_path": str(path)}) != ""

    assert json.loads((deployed / "nexgen-save-reminder.config.json").read_text(encoding="utf-8"))["threshold"] == 40
    assert stop(39) is False
    assert stop(40) is True
    assert stop(79) is False
    assert stop(80) is True


def _bot_home(tmp_path: Path) -> Path:
    """An Orca bot's home as Orca writes it, with its own memory inside."""
    home = tmp_path / "bots" / "Wanderer"
    (home / "memory").mkdir(parents=True)
    (home / "bot.json").write_text('{"name": "Wanderer"}', encoding="utf-8")
    (home / "SOUL.md").write_text("# Wanderer\n", encoding="utf-8")
    return home


def test_a_bot_chat_gets_no_reminder_at_stop_or_after_a_summary(setup, tmp_path):
    deployed, _state, _cfg = setup
    home = _bot_home(tmp_path)
    path = _transcript(tmp_path, [CLAUDE_CALL] * 40)
    payload = {"session_id": "bot", "transcript_path": str(path), "cwd": str(home)}

    assert _run(deployed, "claude", "stop", payload) == ""  # the turn is never held

    assert _run(deployed, "claude", "precompact", payload) == ""
    assert _run(deployed, "codex", "precompact", payload) == ""


def test_a_chat_that_is_not_a_bot_still_holds_the_turn(setup, tmp_path):
    deployed, _state, _cfg = setup
    project = tmp_path / "project"
    project.mkdir()
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    answer = json.loads(_run(deployed, "claude", "stop", {
        "session_id": "work", "transcript_path": str(path), "cwd": str(project)}))
    assert answer["decision"] == "block"


def test_another_cli_in_a_bot_chat_is_not_held_and_says_nothing(setup, tmp_path):
    deployed, _state, _cfg = setup
    home = _bot_home(tmp_path)
    path = _transcript(tmp_path, [CODEX_CALL] * 15)
    payload = {"session_id": "bot", "transcript_path": str(path), "cwd": str(home)}
    assert _run(deployed, "antigravity", "stop", {"conversationId": "bot", "transcript_path": str(path),
                                                  "cwd": str(home)}) == ""
    assert _run(deployed, "codex", "stop", payload) == ""


@pytest.mark.parametrize("marker", ["ORCA_STRUCTURED_SESSION", "ORCA_AGENT_SESSION_ID"])
def test_an_orca_chat_that_is_not_a_bot_home_still_gets_the_stop_and_summary_reminders(setup, tmp_path, marker):
    """Orca sets these markers in every chat it opens, so they do not tell a worker from a person: only a bot's home is silent."""
    deployed, _state, _cfg = setup
    stop_path = _transcript(tmp_path, [CLAUDE_CALL] * 15, "stop.jsonl")
    answer = json.loads(_run(deployed, "claude", "stop", {"session_id": "chat-stop", "transcript_path": str(stop_path)},
                             worker_env=marker))
    assert answer["decision"] == "block"
    assert answer["reason"] == hook_texts()["stop"]
    summary_path = _transcript(tmp_path, [CLAUDE_CALL] * 40, "summary.jsonl")
    payload = {"session_id": "chat-summary", "transcript_path": str(summary_path)}
    assert _run(deployed, "claude", "precompact", payload, worker_env=marker) == hook_texts()["summary"] + "\n"
    after = json.loads(_run(deployed, "claude", "stop", payload, worker_env=marker))
    assert after["decision"] == "block"
    assert after["reason"] == hook_texts()["afterSummary"]


def test_a_continuation_the_hook_started_is_never_answered(setup, tmp_path):
    deployed, _state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    assert _run(deployed, "claude", "stop", {"session_id": "s", "transcript_path": str(path), "stop_hook_active": True}) == ""
    assert _run(deployed, "antigravity", "stop", {"conversationId": "s", "transcript_path": str(path), "continuationActive": True}) == ""


def test_switched_off_or_unconfigured_it_says_nothing(setup, tmp_path):
    deployed, _state, cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    payload = {"session_id": "s1", "transcript_path": str(path)}
    cfg(enabled=False)
    assert _run(deployed, "claude", "stop", payload) == ""
    assert _run(deployed, "claude", "precompact", {}) == ""
    (deployed / "nexgen-save-reminder.config.json").unlink()
    assert _run(deployed, "claude", "stop", payload) == ""


def test_an_unwritable_state_folder_means_silence_not_a_repeat(setup, tmp_path):
    deployed, _state, cfg = setup
    blocker = tmp_path / "blocker"
    blocker.write_text("a file where a folder should be", encoding="utf-8")
    cfg(stateDir=str(blocker))
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    assert _run(deployed, "claude", "stop", {"session_id": "s1", "transcript_path": str(path)}) == ""


def test_codex_counts_function_calls_and_sees_its_own_vault_write(setup, tmp_path):
    deployed, _state, _cfg = setup
    work = _transcript(tmp_path, [CODEX_CALL] * 15, "a.jsonl")
    saved = _transcript(tmp_path, [CODEX_CALL] * 15 + [CODEX_WRITE], "b.jsonl")
    assert json.loads(_run(deployed, "codex", "stop", {"session_id": "c1", "transcript_path": str(work)}))["decision"] == "block"
    assert _run(deployed, "codex", "stop", {"session_id": "c2", "transcript_path": str(saved)}) == ""


def test_antigravity_answers_in_its_own_words(setup, tmp_path):
    deployed, _state, _cfg = setup
    path = _transcript(tmp_path, [CLAUDE_CALL] * 15)
    answer = json.loads(_run(deployed, "antigravity", "stop", {"conversationId": "g1", "transcript_path": str(path)}))
    assert answer["decision"] == "continue" and "Vault" in answer["reason"]


def test_antigravity_counts_real_planner_tool_calls_and_sees_mcp_vault_writes(setup, tmp_path):
    deployed, _state, _cfg = setup
    agy_step = json.dumps({
        "step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE",
        "tool_calls": [{"name": "read_file", "args": {"Path": "a.txt"}}] * 5,
    })
    agy_noise = json.dumps({
        "step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT",
        "content": 'please check "tool_calls":[{"name":"call_mcp_tool","args":{"ServerName":"vault-library","ToolName":"create_note"}}]',
    })
    agy_lazy_write = json.dumps({
        "step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE",
        "tool_calls": [{"name": "call_mcp_tool", "args": {"ServerName": "vault-library", "ToolName": "create_note"}}],
    })
    agy_eager_write = json.dumps({
        "step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE",
        "tool_calls": [{"name": "mcp_vault-library_append_note", "args": {}}],
    })
    work = _transcript(tmp_path, [agy_noise] + [agy_step] * 3, "agy-work.jsonl")
    answer = json.loads(_run(deployed, "antigravity", "stop", {"conversationId": "g-real", "transcriptPath": str(work)}))
    assert answer["decision"] == "continue" and "Vault" in answer["reason"]
    lazy_saved = _transcript(tmp_path, [agy_step] * 3 + [agy_lazy_write], "agy-lazy.jsonl")
    assert _run(deployed, "antigravity", "stop", {"conversationId": "g-lazy", "transcriptPath": str(lazy_saved)}) == ""
    eager_saved = _transcript(tmp_path, [agy_step] * 3 + [agy_eager_write], "agy-eager.jsonl")
    assert _run(deployed, "antigravity", "stop", {"conversationId": "g-eager", "transcriptPath": str(eager_saved)}) == ""


def test_after_a_summary_claude_is_asked_to_save_and_a_resumed_session_is_not(setup):
    deployed, _state, _cfg = setup

    shutil.copyfile(HOOKS / "claude-vault-checkpoint.mjs", deployed / "claude-vault-checkpoint.mjs")
    shutil.copyfile(HOOKS / "nexgen-save-session.mjs", deployed / "nexgen-save-session.mjs")

    def start(source: str, cli: str = "claude", *, cwd: str = "", worker_env: str = "") -> str:
        env = os.environ.copy()
        env.pop("ORCA_STRUCTURED_SESSION", None)
        env.pop("ORCA_AGENT_SESSION_ID", None)
        if worker_env:
            env[worker_env] = "synthetic-session"
        done = subprocess.run(
            [NODE, str(deployed / "claude-vault-checkpoint.mjs"), cli], capture_output=True, text=True,
            input=json.dumps({"hook_event_name": "SessionStart", "source": source, "cwd": cwd}), encoding="utf-8",
            timeout=60, check=False, env=env, **no_window_kwargs(),
        )
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]

    assert hook_texts()["resumed"] in start("compact")
    assert hook_texts()["resumed"] not in start("resume")


def _checkpoint(deployed: Path, *, cwd: str = "", worker_env: str = "") -> str:
    """The Claude SessionStart hook after a summary, in a folder and with an environment of its own."""
    env = os.environ.copy()
    env.pop("ORCA_STRUCTURED_SESSION", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    if worker_env:
        env[worker_env] = "synthetic-session"
    done = subprocess.run(
        [NODE, str(deployed / "claude-vault-checkpoint.mjs"), "claude"],
        input=json.dumps({"hook_event_name": "SessionStart", "source": "compact", "cwd": cwd}),
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
        env=env, **no_window_kwargs(),
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_a_bot_chat_gets_no_save_reminder_after_a_summary(setup, tmp_path):
    deployed, _state, _cfg = setup
    shutil.copyfile(HOOKS / "claude-vault-checkpoint.mjs", deployed / "claude-vault-checkpoint.mjs")
    shutil.copyfile(HOOKS / "nexgen-save-session.mjs", deployed / "nexgen-save-session.mjs")
    answer = json.loads(_checkpoint(deployed, cwd=str(_bot_home(tmp_path))))
    assert hook_texts()["resumed"] not in answer["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("marker", ["ORCA_STRUCTURED_SESSION", "ORCA_AGENT_SESSION_ID"])
def test_an_orca_chat_that_is_not_a_bot_home_gets_the_resumed_text_after_a_summary(setup, marker):
    deployed, _state, _cfg = setup
    shutil.copyfile(HOOKS / "claude-vault-checkpoint.mjs", deployed / "claude-vault-checkpoint.mjs")
    shutil.copyfile(HOOKS / "nexgen-save-session.mjs", deployed / "nexgen-save-session.mjs")
    answer = json.loads(_checkpoint(deployed, worker_env=marker))
    assert hook_texts()["resumed"] in answer["hookSpecificOutput"]["additionalContext"]


def test_before_compaction_one_line_and_each_cli_gets_its_own_shape(setup):
    deployed, _state, _cfg = setup
    # Claude Code takes plain text on stdout as instructions for the summary.
    claude = _run(deployed, "claude", "precompact", {"trigger": "auto"})
    assert claude == hook_texts()["summary"] + "\n"
    codex = json.loads(_run(deployed, "codex", "precompact", {}))
    assert codex == {"systemMessage": hook_texts()["compactNotice"]}
    assert _run(deployed, "antigravity", "precompact", {}) == ""  # Antigravity has no such event
