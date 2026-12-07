"""The guardian's `plain` line speaks the person's language: English in the code, Italian from the catalog."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core import thirdparty_guard as guard  # noqa: E402
from nexgen_core.locales.it import MESSAGES  # noqa: E402

CASES = [
    ("1.2.3", "1.2.4", "A small touch-up (1.2.3 -> 1.2.4)", "Piccolo ritocco (1.2.3 -> 1.2.4)"),
    ("1.2.3", "1.3.0", "It brings new things", "Ci sono novità dentro"),
    ("1.2.3", "2.0.0", "A big jump", "Salto grosso"),
    ("1.2.3", "1.2.3", "Nothing new", "Niente di nuovo"),
    ("2026.1", "2026.2", "written in an unusual way", "scritta in modo strano"),
]


@pytest.mark.parametrize("pinned, latest, english, italian", CASES)
def test_the_npm_verdict_follows_the_language(monkeypatch, pinned, latest, english, italian) -> None:
    for language, expected in (("en", english), ("it", italian)):
        monkeypatch.setattr(i18n, "_language", language)
        assert expected in guard.judge_npm_package("pkg", pinned, latest).plain


@pytest.mark.parametrize("module", ["thirdparty_guard", "thirdparty_guard_scope", "skill_add_judge"])
def test_every_translated_line_of_the_guardian_has_its_italian(module) -> None:
    tree = ast.parse((SCRIPTS_DIR / "nexgen_core" / f"{module}.py").read_text(encoding="utf-8"))
    sentences = [
        node.args[0].value for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t"
    ]
    assert sentences
    assert [s for s in sentences if s not in MESSAGES] == []
