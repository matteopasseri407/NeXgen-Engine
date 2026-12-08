"""docs/auto-save.md says what was tried, how to tell whether saving works, and that no count exists."""
from __future__ import annotations

from pathlib import Path

import pytest
from nexgen_core.checks.save_reminder_checks import EXPECTED_EVENTS

REPO = Path(__file__).resolve().parents[3]
PAGES = [REPO / "docs" / "auto-save.md", REPO / "docs" / "it" / "auto-save.md"]


ASSISTANTS = {
    "Claude Code": "claude", "Codex": "codex", "OpenCode": "opencode", "Antigravity": "antigravity",
    "DeepSeek Harness": "dsh", "OpenClaw": "openclaw",
}
#: The doctor's name of each event, in the order of the table's columns.
COLUMNS = (("SessionStart",), ("PreCompact", "compaction"), ("Stop",))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.parent.name + "/" + p.name)
def test_the_table_says_no_exactly_where_the_doctor_expects_no_reminder(page: Path) -> None:
    lines = page.read_text(encoding="utf-8").splitlines()
    for label, runtime in ASSISTANTS.items():
        # The first row of that name is the table of the three moments.
        row = next(line for line in lines if line.startswith(f"| {label} |"))
        for cell, events in zip(row.split("|")[2:5], COLUMNS):
            expected = any(event in EXPECTED_EVENTS.get(runtime, ()) for event in events)
            says_no = cell.split()[0] in ("no", "non")
            assert says_no is not expected, (label, events, cell)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.parent.name + "/" + p.name)
def test_the_table_has_one_row_per_assistant_with_the_proven_facts(page: Path) -> None:
    rows = {
        line.split("|")[1].strip(): line for line in page.read_text(encoding="utf-8").splitlines()
        if line.startswith("| ") and line.split("|")[1].strip() in set(ASSISTANTS)
    }
    assert set(rows) == set(ASSISTANTS)
    assert rows["Claude Code"].count("|") == rows["Antigravity"].count("|")
    for name, row in rows.items():
        assert len(row.split("|")) == 7, name  # five cells between the outer bars


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.parent.name + "/" + p.name)
def test_it_gives_a_measure_and_does_not_invent_a_counter(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    assert "git -C" in text and "log --since" in text  # the real signal: one commit per write
    assert "save-reminder" in text  # the other one: the placeholders the end hook leaves
    assert "nexgen vault stats" not in text and "nexgen save stats" not in text
