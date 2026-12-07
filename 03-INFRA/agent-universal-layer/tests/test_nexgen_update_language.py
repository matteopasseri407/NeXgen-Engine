"""Lines a person read half in English: the update check, and the third-party bump's note about MCP files."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import guard, i18n, renderer, thirdparty_bump_finish, updater_plan  # noqa: E402 - sys.path shim


@pytest.mark.parametrize("lang, expected", [("en", ("Engine: ", "Current: v1.2.3", "Latest released target: v2.0.0")),
                                            ("it", ("Motore: ", "Installata: v1.2.3", "Ultima versione pubblicata: v2.0.0"))])
def test_the_update_announcement_speaks_the_language_asked(lang, expected, monkeypatch, capsys) -> None:
    monkeypatch.setattr(i18n, "_language", lang)
    target = SimpleNamespace(channel="stable", channel_target=None, ref="v2.0.0")

    updater_plan.announce(None, Path("engine"), Path("data"), "1.2.3", target)

    out = capsys.readouterr().out
    assert all(line in out for line in expected), out


@pytest.mark.parametrize("pending, said", [({}, False), ({Path("config.json"): "{}"}, True)])
def test_the_bump_announces_mcp_files_only_when_one_differs(pending, said, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(i18n, "_language", "en")
    asked: list[str] = []

    class Renderer:
        last_errors: dict = {}

        def __init__(self, **_kwargs) -> None: ...

        def pending_changes(self, cli: str) -> dict:
            asked.append(cli)
            return pending

        def render_all(self, write: bool = False) -> dict[str, bool]:
            return {"claude": True}

    monkeypatch.setattr(renderer, "McpRenderer", Renderer)

    notes = thirdparty_bump_finish._rematerialize(tmp_path, tmp_path, False, True)

    assert (notes == ["MCP configurations regenerated for every CLI"]) is said and bool(notes) is said
    if not pending:  # nothing differs, so every target was looked at, the two served again included
        assert {"openclaw", "dsh", "claude", "codex"} <= set(asked)
    assert guard._mcp_would_change(Renderer()) is said
