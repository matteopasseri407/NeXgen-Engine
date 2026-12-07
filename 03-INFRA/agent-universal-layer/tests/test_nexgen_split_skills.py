"""The skills born from splitting the instruction file: they fire, stay short, and are declared.

Skills of optional modules ship declared off, because the engine cannot tie a skill to a module.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

LAYER = Path(__file__).resolve().parents[1]
SKILLS = LAYER / "skills"
MANIFEST = SKILLS / "skills.manifest.yaml.example"

BORN_FROM_THE_SPLIT = (
    "nexgen-working-style", "nexgen-orchestrate", "nexgen-browser-and-web",
    "nexgen-layer-sync", "vault-write-rules", "nexgen-secrets",
)
MODULE_SKILLS = ("nexgen-n8n", "nexgen-firecrawl", "nexgen-ocr")


def _frontmatter(skill: str) -> dict:
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n"), skill
    return yaml.safe_load(text.split("---\n", 2)[1])


@pytest.mark.parametrize("skill", BORN_FROM_THE_SPLIT + MODULE_SKILLS)
def test_a_split_skill_fires_and_stays_short(skill: str) -> None:
    meta = _frontmatter(skill)
    assert meta["name"] == skill
    assert meta["description"].startswith("Use ")
    assert len(meta["description"]) <= 420
    body = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert len(body) <= 3500


def test_the_manifest_declares_them_and_module_skills_ship_off() -> None:
    declared = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["skills"]
    for skill in BORN_FROM_THE_SPLIT:
        assert declared[skill]["origin"] == "engine"
        assert declared[skill]["targets"]
    for skill in MODULE_SKILLS:
        assert declared[skill]["origin"] == "engine"
        assert declared[skill]["targets"] == []


def test_every_path_a_split_skill_cites_exists() -> None:
    root = LAYER.parents[1]
    for skill in BORN_FROM_THE_SPLIT + MODULE_SKILLS:
        body = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
        for cited in re.findall(r"`((?:03-INFRA|docs|99-INDEX)/[A-Za-z0-9_./-]+\.(?:md|yaml|py))`", body):
            assert (root / cited).exists(), f"{skill} cites {cited}"
