"""The summary every third-party update leaves behind: one shape for the terminal, the JSON and the state file.

Fully offline: only a temporary state folder.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core import thirdparty_summary as summary  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _updated() -> dict:
    return {"name": "unslop", "kind": "skill", "from": "a" * 40, "to": "b" * 40}


def _waiting() -> dict:
    return {"name": "outlook", "kind": "mcp", "from": "0.171.0", "to": "0.199.0",
            "reason": "Something new inside", "approvable": True, "refused": False,
            "command": "nexgen mcp update --approve outlook"}


def test_a_fresh_summary_has_every_field_a_bot_reads():
    fresh = summary.empty(1000.0)
    assert fresh == {"ok": True, "checked_at": 1000.0, "updated": [], "waiting": [], "retired": [],
                     "unchanged": 0, "rolled_back": [], "published": False, "notes": []}


def test_the_terminal_text_names_what_moved_what_waits_and_how_to_approve():
    run = summary.empty(1000.0)
    run["updated"] = [_updated()]
    run["waiting"] = [_waiting()]
    run["retired"] = [{"name": "memory", "kind": "mcp", "version": "2026.8.31",
                       "publisher_says": "use the new name", "todo": "pick another version"}]
    run["rolled_back"] = [{"name": "supabase", "kind": "mcp", "reason": "it did not start"}]
    run["unchanged"] = 7
    text = summary.render(run)
    assert "unslop" in text and "aaaaaaaaa -> bbbbbbbbb" in text
    assert "outlook" in text and "nexgen mcp update --approve outlook" in text
    assert "memory" in text and "supabase" in text and "it did not start" in text
    assert "7" in text
    assert len(text.splitlines()) <= 14


def test_nothing_to_report_is_one_short_line():
    text = summary.render(summary.empty(1000.0))
    assert len(text.splitlines()) <= 3


def test_state_file_keeps_last_runs_that_changed_something(tmp_path: Path):
    state = tmp_path / "state"
    quiet = summary.empty(1000.0)
    assert summary.record(state, quiet) is False  # nothing changed: nothing written
    assert not summary.state_path(state).exists()

    moved = summary.empty(2000.0)
    moved["updated"] = [_updated()]
    assert summary.record(state, moved) is True
    saved = json.loads(summary.state_path(state).read_text(encoding="utf-8"))
    assert saved["last"]["updated"][0]["name"] == "unslop"
    assert len(saved["runs"]) == 1

    # The same quiet run afterwards writes nothing new.
    before = summary.state_path(state).read_text(encoding="utf-8")
    again = summary.empty(3000.0)
    assert summary.record(state, again) is False
    assert summary.state_path(state).read_text(encoding="utf-8") == before


def test_a_new_waiting_item_is_news_but_the_same_one_is_not(tmp_path: Path):
    state = tmp_path / "state"
    run = summary.empty(1000.0)
    run["waiting"] = [_waiting()]
    assert summary.record(state, run) is True
    repeat = summary.empty(5000.0)
    repeat["waiting"] = [_waiting()]
    assert summary.record(state, repeat) is False
    assert summary.read_state(state)["last"]["checked_at"] == 1000.0
    assert summary.read_state(state)["runs"] == []  # waiting alone is not a run that changed something


def test_runs_are_capped(tmp_path: Path):
    state = tmp_path / "state"
    for n in range(summary.KEEP_RUNS + 4):
        run = summary.empty(1000.0 + n)
        run["updated"] = [{**_updated(), "to": f"{n:040d}"}]
        summary.record(state, run)
    assert len(summary.read_state(state)["runs"]) == summary.KEEP_RUNS


def test_a_corrupt_state_file_reads_as_empty(tmp_path: Path):
    state = tmp_path / "state"
    summary.state_path(state).parent.mkdir(parents=True)
    summary.state_path(state).write_text("{not json", encoding="utf-8")
    assert summary.read_state(state) == {"last": None, "runs": [], "held_back": []}


def test_held_back_survives_and_is_looked_up_by_name_and_version(tmp_path: Path):
    state = tmp_path / "state"
    run = summary.empty(1000.0)
    run["rolled_back"] = [{"name": "supabase", "kind": "mcp", "reason": "it did not start"}]
    summary.record(state, run, held_back=[{"name": "supabase", "kind": "mcp", "version": "0.21.0",
                                           "reason": "it did not start", "at": 1000.0}])
    held = summary.read_state(state)["held_back"]
    assert summary.is_held_back(held, "supabase", "0.21.0") is True
    assert summary.is_held_back(held, "supabase", "0.22.0") is False
