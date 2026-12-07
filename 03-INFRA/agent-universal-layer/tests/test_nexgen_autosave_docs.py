"""docs/auto-save.md says what was tried, how to tell whether saving works, and that no count exists."""
from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
PAGES = [REPO / "docs" / "auto-save.md", REPO / "docs" / "it" / "auto-save.md"]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.parent.name + "/" + p.name)
def test_the_table_has_one_row_per_assistant_with_the_proven_facts(page: Path) -> None:
    rows = {
        line.split("|")[1].strip(): line for line in page.read_text(encoding="utf-8").splitlines()
        if line.startswith("| ") and line.split("|")[1].strip() in {"Claude Code", "Codex", "OpenCode", "Antigravity"}
    }
    assert set(rows) == {"Claude Code", "Codex", "OpenCode", "Antigravity"}
    assert rows["Claude Code"].count("|") == rows["Antigravity"].count("|")
    for name, row in rows.items():
        assert len(row.split("|")) == 7, name  # five cells between the outer bars


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.parent.name + "/" + p.name)
def test_it_gives_a_measure_and_does_not_invent_a_counter(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    assert "git -C" in text and "log --since" in text  # the real signal: one commit per write
    assert "save-reminder" in text  # the other one: the placeholders the end hook leaves
    assert "nexgen vault stats" not in text and "nexgen save stats" not in text
