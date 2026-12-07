"""The titles and labels of the `nexgen info` screen follow the person's language, like the rest of the program.

They were English whatever the language was set to. The JSON is untouched: its keys and values never translate.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.tools import info  # noqa: E402

FAKE = {
    "version": "9.9.9", "os": "Test x", "host": "pc", "python": "3.12", "vault_path": "/v", "engine_root": "/e",
    "runtimes": ["Codex"], "modules": [], "secrets": "unconfigured", "doctor": "operational", "notes_count": 3,
    "last_sync_at": None, "extensions": {"mcp": [], "skills": [], "modules": []},
}


@pytest.fixture(autouse=True)
def _language():
    yield
    i18n.set_language(None)


def _screen() -> str:
    original = info.get_engine_info
    info.get_engine_info = lambda vault_data=None: dict(FAKE)
    try:
        return info.render_info()
    finally:
        info.get_engine_info = original


def test_the_italian_screen_has_italian_titles_and_labels():
    i18n.set_language("it")
    text = _screen()
    for expected in ("PIANI E ASSISTENTI", "SICUREZZA E DIAGNOSI", "COMPORTAMENTO", "Comportamento:", "Salute:", "3 note"):
        assert expected in text, expected
    for gone in ("PLANES & RUNTIMES", "SECURITY & DIAGNOSTICS", "AI OPERATING LAYER", "Secrets Store"):
        assert gone not in text, gone


def test_the_english_screen_is_what_it_always_was():
    i18n.set_language("en")
    text = _screen()
    for expected in ("PLANES & RUNTIMES", "SECURITY & DIAGNOSTICS", "AI OPERATING LAYER", "• Behavior:", "• Secrets Store:", "3 notes"):
        assert expected in text, expected


def test_the_columns_stay_aligned_in_both_languages():
    for language in ("en", "it"):
        i18n.set_language(language)
        rows = [line for line in _screen().splitlines() if line.startswith("  • ") and line.split(":", 1)[0].count(" ") <= 4]
        cells = [line.split(":", 1)[1] for line in rows[:3]]
        starts = {len(cell) - len(cell.lstrip()) + len(line.split(":", 1)[0]) for cell, line in zip(cells, rows)}
        assert len(starts) == 1, (language, rows[:3])
