"""`nexgen info` counts the assistants it lists."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.tools import info  # noqa: E402


@pytest.mark.parametrize("language, words", [("en", "Target Runtimes"), ("it", "assistenti di destinazione")])
def test_the_number_is_the_length_of_the_list(monkeypatch, language: str, words: str) -> None:
    monkeypatch.setattr(i18n, "_language", language)
    text = "\n".join(info._planes({"runtimes": ["one", "two", "three"]}))
    assert f"3 {words}" in text
