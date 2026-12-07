"""The way back in the upgrade page works: align after the reset, and a command for the jump that prints none."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("page", ["docs/upgrade.md", "docs/it/upgrade.md"])
def test_the_way_back_by_hand_aligns_the_machine_and_covers_the_jump_to_4(page: str) -> None:
    text = (ROOT / page).read_text(encoding="utf-8")
    jump = text[text.index("3.4.0", text.index("reset --hard <")):]
    assert "reflog" in jump and "merge v4.0.0" in jump
    steps = jump[jump.index("reset --hard <"):]
    assert "nexgen sync" in steps[: steps.index("\n## ")]
