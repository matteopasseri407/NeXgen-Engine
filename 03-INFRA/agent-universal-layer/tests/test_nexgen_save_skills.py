"""The two save skills fire without being asked, and both look for the notes a new fact makes wrong."""
from __future__ import annotations

from pathlib import Path

import yaml

SKILLS = Path(__file__).resolve().parents[1] / "skills"


def _skill(name: str) -> tuple[dict, str]:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    _, front, body = text.split("---", 2)
    return yaml.safe_load(front), body


def test_vault_save_fires_without_a_request_and_searches_for_contradicted_notes():
    meta, body = _skill("vault-save")
    assert "without being asked" in meta["description"] and "durable fact" in meta["description"]
    assert "contradict" in body and "superseded" in body and "never delete" in body.lower()


def test_vault_close_makes_the_contradiction_round():
    _, body = _skill("vault-close")
    assert "contradict" in body and "superseded" in body
