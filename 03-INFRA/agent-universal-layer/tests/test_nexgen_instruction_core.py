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


def test_the_handoff_makes_a_worker_build_its_eyes_before_any_change() -> None:
    """A worker that cannot see the result cannot show it improved.

    The rule ships in three places, so it is checked in all three: a change that
    drops it from one of them silently brings back work justified by words.
    """
    skill = (SKILLS / "nexgen-orchestrate" / "SKILL.md").read_text(encoding="utf-8")
    template = (LAYER / "templates" / "cheap-model-handoff.md").read_text(encoding="utf-8")
    discipline = (SKILLS / "nexgen-discipline" / "SKILL.md").read_text(encoding="utf-8")
    for text in (skill, template):
        assert "before and after" in text
        assert "suggestions, not constraints" in text
        assert "debug print" in text
    assert "Before changing anything" in template
    assert "Before it changes anything" in skill
    assert "measurement taken before the change" in discipline


def test_the_handoff_asks_for_verified_and_presumed_facts_before_the_result() -> None:
    """A worker's report says which external facts it checked and which it only assumed.

    The section ships in the handoff template and in the orchestration skill; a presumed fact the
    result rests on comes first, so the coordinator sees it before accepting anything.
    """
    skill = (SKILLS / "nexgen-orchestrate" / "SKILL.md").read_text(encoding="utf-8")
    template = (LAYER / "templates" / "cheap-model-handoff.md").read_text(encoding="utf-8")
    assert "Verified and presumed" in template
    assert "Verified from the real thing" in template and "Presumed, not checked" in template
    assert "Put first any presumed fact" in template
    assert "*verified*" in skill and "*presumed*" in skill
    assert "reports once, at the end" in skill
    assert "midway only for a red check" in skill


def test_the_local_worker_adapter_is_short_and_cites_nothing_the_engine_does_not_ship() -> None:
    text = (LAYER / "instructions" / "LOCAL-WORKER.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 60
    assert "local-model-agent" not in text
    assert (LAYER.parents[1] / "docs" / "local-models.md").is_file()
    assert "docs/local-models.md" in text
    assert "nexgen local status" in text
