"""`doctor --fix` takes the retired assistants out of the person's manifests, and the engine skills it dropped.

A manifest written for an older engine names retired assistants (here the fake `gone-cli` and `gone-too`) in dozens of `targets:` lines. The engine skips them and says so;
this is the command that removes them: only those names, only on `targets` and `lazy_targets` lines, every comment, the
order and the rest of the file untouched. `--dry-run` lists the lines and writes nothing.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import config, doctor as doctor_mod, manifest_repairs  # noqa: E402
from nexgen_core.report import Report  # noqa: E402

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _retired_names_are_fake(monkeypatch):
    """The repair reads the engine's list of retired targets; the tests pin a made-up list, so no real assistant is named."""
    monkeypatch.setattr(config, "RETIRED_TARGETS", frozenset({"gone-cli", "gone-too"}))

MCP = """\
schema_version: 1
servers:
  # the browser
  playwright:
    exposure: lazy
    command: node
    targets: [claude, codex, antigravity, opencode, gone-cli, gone-too]   # all of them
    lazy_targets: ["claude", "gone-too", "codex"]
  mine:
    command: node
    targets:
      - claude
      - gone-cli
      - codex
  only-old:
    command: node
    targets: [gone-cli]
"""
SKILLS = """\
skills:
  nexgen-council:
    origin: engine
    targets: [claude, codex]
    exposure: core

  riassunto:
    origin: vault
    targets: [claude, gone-cli]
"""


def _vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    (vault / "03-INFRA" / "agent-universal-layer" / "mcp").mkdir(parents=True)
    (vault / "03-INFRA" / "agent-universal-layer" / "skills").mkdir(parents=True)
    (vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml").write_text(MCP, encoding="utf-8", newline="")
    (vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml").write_text(
        SKILLS, encoding="utf-8", newline="")
    return vault


def _mcp(vault: Path) -> Path:
    return vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"


def _skills(vault: Path) -> Path:
    return vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"


def test_only_the_retired_names_go_and_the_line_keeps_everything_else(tmp_path):
    vault = _vault(tmp_path)

    done = manifest_repairs.repair_retired_targets(vault, dry_run=False)

    text = _mcp(vault).read_text(encoding="utf-8")
    assert "targets: [claude, codex, antigravity, opencode]   # all of them" in text
    assert 'lazy_targets: ["claude", "codex"]' in text
    assert "    targets:\n      - claude\n      - codex\n" in text
    assert "    targets: []\n" in text
    assert "# the browser" in text
    assert "gone-cli" not in text and "gone-too" not in text
    assert "gone-cli" not in _skills(vault).read_text(encoding="utf-8")
    assert {(item["file"], item["line"]) for item in done} >= {("mcp/manifest.yaml", 7), ("mcp/manifest.yaml", 8)}
    assert all(item["removed"] for item in done)


def test_a_dry_run_lists_the_lines_and_writes_nothing(tmp_path):
    vault = _vault(tmp_path)

    plan = manifest_repairs.repair_retired_targets(vault, dry_run=True)

    assert _mcp(vault).read_text(encoding="utf-8") == MCP
    assert _skills(vault).read_text(encoding="utf-8") == SKILLS
    first = next(item for item in plan if item["line"] == 7 and item["file"] == "mcp/manifest.yaml")
    assert first["key"] == "targets" and first["removed"] == ["gone-cli", "gone-too"]
    json.dumps(plan)


def test_a_second_run_finds_nothing_and_a_crlf_file_stays_crlf(tmp_path):
    vault = _vault(tmp_path)
    _mcp(vault).write_bytes(MCP.replace("\n", "\r\n").encode("utf-8"))

    manifest_repairs.repair_retired_targets(vault, dry_run=False)

    assert manifest_repairs.repair_retired_targets(vault, dry_run=False) == []
    raw = _mcp(vault).read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"") and b"\r\r" not in raw
    config.load_mcp_manifest(_mcp(vault))


def test_a_backup_is_kept_and_the_result_still_loads(tmp_path):
    vault = _vault(tmp_path)

    manifest_repairs.repair_retired_targets(vault, dry_run=False)

    saved = [path for path in _mcp(vault).parent.iterdir() if ".bak" in path.name]
    assert saved and saved[0].read_text(encoding="utf-8") == MCP
    assert "playwright" in config.load_mcp_manifest(_mcp(vault))["servers"]


def test_the_engine_skill_rows_it_no_longer_ships_go_and_the_persons_own_stay(tmp_path):
    vault = _vault(tmp_path)
    engine = tmp_path / "engine"
    (engine / "agent-universal-layer" / "skills" / "nexgen-doctor").mkdir(parents=True)
    (engine / "agent-universal-layer" / "skills" / "nexgen-doctor" / "SKILL.md").write_text("x", encoding="utf-8")

    plan = manifest_repairs.repair_retired_skill_rows(vault, engine, dry_run=True)
    assert [item["name"] for item in plan] == ["nexgen-council"]
    assert "nexgen-council:" in _skills(vault).read_text(encoding="utf-8")

    manifest_repairs.repair_retired_skill_rows(vault, engine, dry_run=False)

    text = _skills(vault).read_text(encoding="utf-8")
    assert "nexgen-council" not in text and "riassunto:" in text


def test_doctor_fix_does_both_and_says_so_and_a_reading_run_changes_nothing(tmp_path, monkeypatch):
    vault = _vault(tmp_path)
    engine = tmp_path / "engine"
    (engine / "agent-universal-layer" / "skills" / "nexgen-doctor").mkdir(parents=True)
    (engine / "agent-universal-layer" / "skills" / "nexgen-doctor" / "SKILL.md").write_text("x", encoding="utf-8")
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=engine, state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod.schedule, "run_in_order", lambda checks, **_kwargs: Report())
    monkeypatch.setattr(doctor_mod.schedule, "run", lambda checks, **_kwargs: Report())

    assert doc._diagnose(False).notes == [] and _mcp(vault).read_text(encoding="utf-8") == MCP

    notes = "\n".join(doc._diagnose(True).notes)

    assert "gone-cli" not in _mcp(vault).read_text(encoding="utf-8")
    assert "nexgen-council" not in _skills(vault).read_text(encoding="utf-8")
    assert "gone-cli" in notes and "nexgen-council" in notes


def test_the_warning_is_printed_once_per_run_and_names_the_command(tmp_path, caplog):
    vault = _vault(tmp_path)
    caplog.set_level(logging.WARNING, logger="nexgen.config")
    config._WARNED_RETIRED.clear()

    for _ in range(5):
        config.load_mcp_manifest(_mcp(vault))

    said = [record.getMessage() for record in caplog.records if "gone-cli" in record.getMessage()]
    assert len(said) == 1
    assert "nexgen doctor --fix" in said[0]


def test_doctor_dry_run_lists_the_lines_and_the_json_has_them(tmp_path, monkeypatch, capsys):
    from nexgen_core import i18n
    from nexgen_core.cli import engine

    i18n.set_language("en")

    vault = _vault(tmp_path)
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=tmp_path / "engine",
                            state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod, "Doctor", lambda: doc)

    assert engine.cmd_doctor(type("A", (), {"dry_run": True, "fix": True, "json": False})()) == 0
    said = capsys.readouterr().out
    assert "gone-cli" in said and "line 7" in said and "nothing was written" in said.lower()
    assert _mcp(vault).read_text(encoding="utf-8") == MCP

    assert engine.cmd_doctor(type("A", (), {"dry_run": True, "fix": True, "json": True})()) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is True and any(item["file"] == "mcp/manifest.yaml" for item in data["repairs"])
    i18n.set_language(None)
