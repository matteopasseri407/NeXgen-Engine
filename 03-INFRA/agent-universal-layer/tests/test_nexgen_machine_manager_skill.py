"""The skill that lets a chat on a phone govern this machine: shipped by the engine, valid, and short.

Its table maps what a person asks to the commands that answer in JSON without
prompting. The commands another branch builds (`mcp target`, `mcp remove`,
`skill target`, `skill list --json`) are cited with the syntax agreed for them.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import yaml

ENGINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENGINE / "scripts"))

from nexgen_core.skill_manifest import load_entries, validate_entries  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.team_roles import load_team, team_dir  # noqa: E402 - sys.path shim for cloned checkout

SKILL = ENGINE / "agent-universal-layer" / "skills" / "nexgen-machine-manager" / "SKILL.md"
EXAMPLE = ENGINE / "agent-universal-layer" / "skills" / "skills.manifest.yaml.example"

COMMANDS = [
    "nexgen doctor --json --summary", "nexgen plan --json", "nexgen sync", "nexgen update --check",
    "nexgen update --yes", "nexgen mcp plan --json", "nexgen mcp target <name> --cli <cli> on|off --json",
    "nexgen mcp add", "nexgen mcp remove <name> --json", "nexgen skill list --json",
    "nexgen skill target <name> --cli <cli> on|off --json", "nexgen team plan --json", "nexgen team offer",
    "nexgen orca plan --json",
]


def _frontmatter() -> tuple[dict, str]:
    match = re.match(r"---\n(.*?)\n---\n(.*)", SKILL.read_text(encoding="utf-8").replace("\r\n", "\n"), re.DOTALL)
    assert match, "SKILL.md must open with a frontmatter block"
    return yaml.safe_load(match.group(1)), match.group(2)


def test_the_frontmatter_names_the_skill_and_says_when_it_applies():
    meta, _ = _frontmatter()

    assert meta["name"] == "nexgen-machine-manager"
    for trigger in ("status", "aligned", "update", "MCP server", "skill", "team", "Orca"):
        assert trigger in meta["description"], trigger


def test_the_body_maps_every_request_to_its_command():
    _, body = _frontmatter()
    body = body.replace("\|", "|")  # a pipe inside a markdown table cell is escaped

    for command in COMMANDS:
        assert command in body, command


def test_the_body_states_the_rules_a_phone_chat_needs():
    _, body = _frontmatter()

    assert "--dry-run" in body and "yes" in body.lower() and "nexgen doctor" in body
    assert "five lines" in body and "never ask for or accept a value" in body.lower()
    assert "never on its own" in body.lower()
    assert len(body.splitlines()) <= 60


def test_the_example_manifest_ships_it_as_an_engine_skill_the_validator_accepts(tmp_path):
    declared = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))["skills"]["nexgen-machine-manager"]
    assert declared["origin"] == "engine" and declared["exposure"] == "core"

    vault = tmp_path / "vault"
    skills = vault / "03-INFRA" / "agent-universal-layer" / "skills"
    skills.mkdir(parents=True)
    shutil.copy(EXAMPLE, skills / "skills.manifest.yaml")
    entries = load_entries(vault, ENGINE, tmp_path / "library")

    assert validate_entries(entries, vault) == []
    assert (entries["nexgen-machine-manager"].source_path / "SKILL.md").is_file()


def test_the_machine_role_carries_the_skill():
    machine = next(r for r in load_team(team_dir(ENGINE)) if r.id == "machine")

    assert "nexgen-machine-manager" in machine.skills
    assert "nexgen-machine-manager" in machine.soul
