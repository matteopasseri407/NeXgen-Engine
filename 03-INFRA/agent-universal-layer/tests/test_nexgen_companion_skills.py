"""A skill that belongs to a module or a server is named by the doctor when that is on and the skill is off."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import doctor as doctor_mod, i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.engine_skill_declarations import companion_skill_notes  # noqa: E402
from nexgen_core.report import Report  # noqa: E402

ENGINE = SCRIPTS_DIR.parent


@pytest.fixture
def vault(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(i18n, "_language", "en")
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    layer = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer"
    (layer / "skills").mkdir(parents=True)
    (layer / "mcp").mkdir()
    (layer / "skills" / "skills.manifest.yaml").write_text(
        "skills:\n  nexgen-n8n:\n    origin: engine\n    targets: []\n"
        "  nexgen-ocr:\n    origin: engine\n    targets: [claude]\n"
        "  nexgen-firecrawl:\n    origin: engine\n    targets: []\n", encoding="utf-8")
    (layer / "mcp" / "manifest.yaml").write_text(
        "schema_version: 1\nservers:\n  firecrawl:\n    transport: stdio\n    command: npx\n"
        "    require_env: FIRECRAWL_API_KEY\n    targets: [claude]\n", encoding="utf-8")
    (layer / "modules.state.yaml").write_text("modules:\n  n8n: local\n  ocr: local\n", encoding="utf-8")
    return tmp_path / "vault"


def test_only_the_skill_that_is_off_while_its_owner_is_on_is_named(vault: Path, monkeypatch) -> None:
    notes = companion_skill_notes(vault, ENGINE)
    assert len(notes) == 1 and "nexgen skill target nexgen-n8n --cli claude on" in notes[0]

    monkeypatch.setenv("FIRECRAWL_API_KEY", "x")
    assert any("nexgen-firecrawl" in note for note in companion_skill_notes(vault, ENGINE))


def test_the_doctor_says_it_as_a_note_and_never_before_a_summary_line(vault: Path, tmp_path: Path, monkeypatch) -> None:
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=ENGINE, state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod, "Doctor", lambda: doc)
    monkeypatch.setattr(doc, "run_diagnostics", lambda apply_remedies=False: Report())

    assert any("nexgen-n8n" in note for note in doctor_mod.diagnose().notes)
    assert doctor_mod.diagnose(summary=True).notes == []
