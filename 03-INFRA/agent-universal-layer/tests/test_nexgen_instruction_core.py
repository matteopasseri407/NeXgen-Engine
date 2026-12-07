"""The instruction file the engine ships is a short core; the rest lives in skills.

The ceiling is a literal on purpose: a change that makes the file grow again fails here instead of
agreeing with itself.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LAYER = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = LAYER.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.tools.required_rules import missing_signatures  # noqa: E402

AGENTS = LAYER / "instructions" / "AGENTS.md"
RULES = LAYER / "instructions" / "required-rules.txt"
SKILLS = LAYER / "skills"

MAX_LINES = 70
MAX_CHARS = 6000

BORN_FROM_THE_SPLIT = (
    "nexgen-working-style", "nexgen-orchestrate", "nexgen-browser-and-web",
    "nexgen-layer-sync", "vault-write-rules", "nexgen-secrets",
)


def test_the_core_stays_short() -> None:
    text = AGENTS.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= MAX_LINES
    assert len(text) <= MAX_CHARS


def test_the_core_carries_every_required_rule() -> None:
    assert missing_signatures(AGENTS, RULES) == []


def test_the_core_names_no_personal_or_optional_stack() -> None:
    text = AGENTS.read_text(encoding="utf-8")
    for word in ("n8n", "firecrawl", "ocr", "oracle", "italian", "matteo", "ollama", "gemma"):
        assert not re.search(rf"\b{word}\b", text, re.IGNORECASE), word


def test_every_skill_the_core_names_ships() -> None:
    text = AGENTS.read_text(encoding="utf-8")
    index = text.split("## Skills", 1)[1]
    named = set(re.findall(r"`([a-z][a-z0-9-]+)`", index)) - {"nexgen"}
    shipped = {p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()}
    assert named - shipped == set()
    for skill in BORN_FROM_THE_SPLIT:
        assert skill in named, skill


def test_the_writing_language_and_style_live_in_the_profile_template() -> None:
    profile = (LAYER.parents[1] / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "Writing language and style" in profile
    working_style = (SKILLS / "nexgen-working-style" / "SKILL.md").read_text(encoding="utf-8")
    assert "99-INDEX/USER-PROFILE.md" in working_style


def test_the_local_worker_adapter_is_short_and_cites_nothing_the_engine_does_not_ship() -> None:
    text = (LAYER / "instructions" / "LOCAL-WORKER.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 60
    assert "local-model-agent" not in text
    assert (LAYER.parents[1] / "docs" / "local-models.md").is_file()
    assert "docs/local-models.md" in text
    assert "nexgen local status" in text
