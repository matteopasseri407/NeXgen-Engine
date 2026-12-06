"""A manifest written before a runtime was retired still loads: the retired name is dropped, once, with a warning."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import config  # noqa: E402


def _warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING and "retired" in r.getMessage()]


def test_a_retired_target_is_dropped_from_an_mcp_manifest_with_one_warning(tmp_path, caplog):
    path = tmp_path / "manifest.yaml"
    path.write_text(
        "schema_version: 1\nservers:\n"
        "  a:\n    command: x\n    targets: [claude, openclaw]\n    lazy_targets: [openclaw, codex]\n"
        "  b:\n    command: y\n    targets: [openclaw]\n",
        encoding="utf-8",
    )
    with caplog.at_level(logging.WARNING):
        servers = config.load_mcp_manifest(path)["servers"]

    assert servers["a"]["targets"] == ["claude"]
    assert servers["a"]["lazy_targets"] == ["codex"]
    assert servers["b"]["targets"] == []
    assert len(_warnings(caplog)) == 1


def test_a_retired_target_is_dropped_from_a_skills_manifest_with_one_warning(tmp_path, caplog):
    path = tmp_path / "skills.manifest.yaml"
    path.write_text(
        "skills:\n  one:\n    origin: engine\n    targets: [claude, openclaw]\n"
        "  two:\n    origin: engine\n    targets: [openclaw, codex]\n",
        encoding="utf-8",
    )
    with caplog.at_level(logging.WARNING):
        skills = config.load_skills_manifest(path)["skills"]

    assert skills["one"]["targets"] == ["claude"]
    assert skills["two"]["targets"] == ["codex"]
    assert len(_warnings(caplog)) == 1


def test_a_manifest_without_a_retired_name_warns_of_nothing(tmp_path, caplog):
    path = tmp_path / "skills.manifest.yaml"
    path.write_text("skills:\n  one:\n    origin: engine\n    targets: [claude]\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        config.load_skills_manifest(path)

    assert _warnings(caplog) == []


def test_a_name_that_was_never_a_runtime_stays_unknown(tmp_path):
    from nexgen_core import skill_manifest

    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        "skills:\n  one:\n    origin: vault\n    targets: [claude, bogus, openclaw]\n", encoding="utf-8",
    )
    # A Vault skill has its folder in the Vault: an `engine` entry whose folder the engine dropped would be
    # retired before validation, and this test is about target names (see test_nexgen_update_from_3_4_0).
    (manifest.parent / "one").mkdir()
    (manifest.parent / "one" / "SKILL.md").write_text("# one\n", encoding="utf-8")
    entries = skill_manifest.load_entries(vault, tmp_path / "engine", tmp_path / "library")

    problems = skill_manifest.validate_entries(entries, vault)

    assert any("bogus" in line for line in problems)
    assert not any("openclaw" in line for line in problems)
