"""A session that did work and never saved is not lost in silence: it is noted, listed, counted and closed.

The real hook run by node writes the register into a fake state folder; the command and the doctor read it.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.cli import main
from nexgen_core.report import Severity
from nexgen_core.save_reminders import REMINDER_SOURCES, SCRIPT_NAME, hook_texts
from nexgen_core.unsaved_sessions import open_sessions

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
NODE = shutil.which("node") or "node"
CALL = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "name": "Bash", "input": {}}]}}
WRITE = {"type": "assistant", "message": {"content": [
    {"type": "tool_use", "id": "w", "name": "mcp__vault-library__append_note", "input": {}}]}}
SECRET_WORDS = "the-content-of-the-conversation"


@pytest.fixture(autouse=True)
def _english():
    import nexgen_core.i18n as i18n

    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def state(tmp_path, monkeypatch) -> Path:
    folder = tmp_path / "state"
    monkeypatch.setenv("AGENT_STATE_DIR", str(folder))
    return folder


def _stop(tmp_path: Path, state: Path, rows: list[dict], session: str = "s1", **extra) -> str:
    deployed = tmp_path / "cli"
    deployed.mkdir(exist_ok=True)
    for name in REMINDER_SOURCES:
        shutil.copyfile(HOOKS / name, deployed / name)
    (deployed / "nexgen-save-reminder.config.json").write_text(
        json.dumps({"enabled": True, "threshold": 15, "stateDir": str(state), "texts": hook_texts()}), encoding="utf-8")
    log = tmp_path / f"{session}.jsonl"
    log.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    payload = {"session_id": session, "transcript_path": str(log), "cwd": "/work/project", **extra}
    done = subprocess.run(
        [NODE, str(deployed / SCRIPT_NAME), "claude", "stop"], input=json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def _work(calls: int = 15) -> list[dict]:
    return [{"type": "user", "message": {"content": SECRET_WORDS}}] + [CALL] * calls


def test_past_the_threshold_the_session_is_noted_without_its_content(tmp_path, state):
    _stop(tmp_path, state, _work(14))
    assert open_sessions(state) == []

    _stop(tmp_path, state, _work(15))

    [entry] = open_sessions(state)
    assert entry["id"] == "claude-s1" and entry["cli"] == "claude" and entry["session"] == "s1"
    assert entry["cwd"] == "/work/project" and entry["calls"] == 15
    assert entry["transcript"] == str(tmp_path / "s1.jsonl") and entry["since"]
    assert SECRET_WORDS not in (state / "unsaved-sessions" / "claude-s1.json").read_text(encoding="utf-8")


def test_a_later_write_closes_it_even_on_the_turn_the_reminder_started(tmp_path, state):
    _stop(tmp_path, state, _work())
    since = open_sessions(state)[0]["since"]
    _stop(tmp_path, state, _work(20))
    assert open_sessions(state)[0]["calls"] == 20 and open_sessions(state)[0]["since"] == since

    assert _stop(tmp_path, state, _work(20) + [WRITE], stop_hook_active=True) == ""

    assert open_sessions(state) == []


def test_the_command_lists_then_closes_one_and_only_new_work_reopens_it(tmp_path, state, capsys):
    _stop(tmp_path, state, _work())

    assert main(["vault", "unsaved", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [s["id"] for s in listed["sessions"]] == ["claude-s1"]
    assert listed["sessions"][0]["log_present"] is True and listed["changed"] is False

    assert main(["vault", "unsaved", "--done", "claude-s1", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is False and len(open_sessions(state)) == 1
    assert main(["vault", "unsaved", "--done", "claude-s1"]) == 0
    assert open_sessions(state) == []
    _stop(tmp_path, state, _work(29))
    assert open_sessions(state) == []  # a few more calls are not a new piece of work
    _stop(tmp_path, state, _work(30))
    assert len(open_sessions(state)) == 1


@pytest.mark.parametrize("wrong", ["claude-nobody", "../claude-s1"])
def test_closing_an_unknown_session_changes_nothing_and_says_what_to_do(tmp_path, state, capsys, wrong):
    _stop(tmp_path, state, _work())

    assert main(["vault", "unsaved", "--done", wrong, "--json"]) == 1

    answer = json.loads(capsys.readouterr().out)
    assert answer["ok"] is False and "nexgen vault unsaved" in answer["remedy"]
    assert len(open_sessions(state)) == 1


@pytest.mark.parametrize(("days", "severity"), [(2, Severity.OK), (9, Severity.WARN)])
def test_the_doctor_counts_them_and_warns_when_the_oldest_passes_seven_days(tmp_path, state, days, severity):
    folder = state / "unsaved-sessions"
    folder.mkdir(parents=True)
    since = (datetime.now(timezone.utc) - timedelta(days=days, hours=1)).isoformat()
    for name, when in (("claude-old", since), ("codex-new", datetime.now(timezone.utc).isoformat())):
        (folder / f"{name}.json").write_text(json.dumps({"id": name, "since": when}), encoding="utf-8")

    outcomes = {o.id: o for o in check_save_reminders(tmp_path / "home", tmp_path / "vault")}

    line = outcomes["save_reminders.unsaved"]
    assert line.severity is severity
    assert "2" in line.message and f"{days} days" in line.message and "nexgen vault unsaved" in line.action
