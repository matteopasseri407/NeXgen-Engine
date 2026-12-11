"""The reminder counts from the last successful Vault write, and reads only what the log gained.

The real hook run by node on fake transcripts and a fake state folder.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from nexgen_core.processes import no_window_kwargs
from nexgen_core.save_reminders import REMINDER_SOURCES, SCRIPT_NAME, hook_texts

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
NODE = shutil.which("node") or "node"
CALL = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "c", "name": "Bash", "input": {}}]}})


def _write(call_id: str) -> str:
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": "mcp__vault-library__append_note", "input": {}}]}})


def _failure(call_id: str) -> str:
    return json.dumps({"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": call_id, "is_error": True}]}})


@pytest.fixture
def chat(tmp_path: Path):
    """One long session: rows are appended to its log, and each `stop` is one end of a turn."""
    deployed, state, log = tmp_path / "cli", tmp_path / "state", tmp_path / "log.jsonl"
    deployed.mkdir()
    for name in REMINDER_SOURCES:
        shutil.copyfile(HOOKS / name, deployed / name)
    (deployed / "nexgen-save-reminder.config.json").write_text(
        json.dumps({"enabled": True, "threshold": 15, "stateDir": str(state), "texts": hook_texts()}), encoding="utf-8")
    log.write_bytes(b"")

    class Chat:
        def __init__(self) -> None:
            self.state, self.log = state, log

        def add(self, *rows: str) -> None:
            with log.open("ab") as handle:
                handle.write(("\n".join(rows) + "\n").encode("utf-8"))

        def run(self, event: str = "stop", **extra) -> str:
            done = subprocess.run(
                [NODE, str(deployed / SCRIPT_NAME), "claude", event],
                input=json.dumps({"session_id": "s", "transcript_path": str(log), **extra}),
                capture_output=True, text=True, encoding="utf-8", timeout=60, check=False, **no_window_kwargs(),
            )
            assert done.returncode == 0, done.stderr
            return done.stdout

        def asked(self, *rows: str) -> bool:
            if rows:
                self.add(*rows)
            return self.run() != ""

        def entry(self) -> dict | None:
            path = state / "unsaved-sessions" / "claude-s.json"
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    return Chat()


def test_a_write_starts_the_count_and_the_reminders_again(chat):
    assert chat.asked(*[CALL] * 15) is True
    assert chat.entry()["calls"] == 15
    assert chat.asked(_write("w1")) is False
    assert chat.entry() is None  # the write closes the entry
    assert chat.asked(*[CALL] * 14) is False
    assert chat.asked(CALL) is True  # 15 calls since the write, not 45 since the first reminder
    assert chat.entry()["calls"] == 15  # and the entry is open again


def test_each_stretch_has_its_own_four_reminders(chat):
    assert [chat.asked(*[CALL] * n) for n in (15, 40, 40, 40, 40)] == [True, True, True, True, False]
    chat.add(_write("w1"))
    assert [chat.asked(*[CALL] * n) for n in (15, 40)] == [True, True]


def test_a_write_that_failed_starts_nothing_again(chat):
    assert chat.asked(*[CALL] * 15) is True
    assert chat.asked(_write("w1"), _failure("w1"), *[CALL] * 38) is False  # 54 since the start, no new stretch
    assert chat.asked(CALL) is True


def test_only_what_the_log_gained_is_read(chat):
    """Rewriting an already counted row in place, same length, changes nothing: it is not read again."""
    filler = json.dumps({"type": "user", "message": {"content": "x" * 200}})
    chat.add(*[CALL] * 10, filler)
    assert chat.asked() is False
    kept = json.loads((chat.state / "save-scan" / "claude-s.json").read_text(encoding="utf-8"))
    assert kept["offset"] == chat.log.stat().st_size and kept["scan"]["calls"] == 10
    data = chat.log.read_bytes()
    chat.log.write_bytes(data.replace(b"tool_use", b"tool_xxx", 1))
    assert chat.asked(*[CALL] * 5) is True


def test_a_half_written_line_waits_and_a_replaced_log_is_read_again(chat):
    chat.add(*[CALL] * 14)
    with chat.log.open("ab") as handle:
        handle.write(CALL[:20].encode("utf-8"))
    assert chat.asked() is False
    with chat.log.open("ab") as handle:
        handle.write((CALL[20:] + "\n").encode("utf-8"))
    assert chat.asked() is True
    chat.log.write_bytes((CALL + "\n").encode("utf-8"))  # shorter: another history
    assert chat.asked() is False
    kept = json.loads((chat.state / "save-scan" / "claude-s.json").read_text(encoding="utf-8"))
    assert kept["scan"]["calls"] == 1


def _after_summary(out: str) -> bool:
    if not out:
        return False
    answer = json.loads(out)
    return answer["decision"] == "block" and answer["reason"] == hook_texts()["afterSummary"]


def test_the_first_stop_after_a_summary_asks_once(chat):
    chat.add(CALL)  # far below the threshold: a summary asks on its own
    chat.run("precompact")
    assert _after_summary(chat.run())
    assert chat.run() == ""
    chat.run("precompact")  # another summary, another request
    assert _after_summary(chat.run())


def test_a_write_after_the_summary_answers_it_but_one_before_does_not(chat):
    chat.add(_write("w1"))
    chat.run("precompact")
    assert _after_summary(chat.run())
    chat.run("precompact")
    chat.add(_write("w2"))
    assert chat.run() == ""
    assert chat.run() == ""


def test_never_while_a_hook_is_already_continuing_the_turn(chat):
    chat.add(CALL)
    chat.run("precompact")
    assert chat.run(stop_hook_active=True) == ""
    assert _after_summary(chat.run())
    assert chat.run(stop_hook_active=True) == ""
