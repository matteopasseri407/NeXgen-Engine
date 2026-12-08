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
    "nexgen mcp add", "nexgen mcp remove <name> --json", "nexgen skills list --json",
    "nexgen skills target <name> --cli <cli> on|off --json", "nexgen team plan --json", "nexgen team offer",
    "nexgen orca plan --json", "nexgen update --check --json", "nexgen update --yes --json",
    "nexgen skills update --check --json", "nexgen mcp update --check --json", "nexgen skills update --show <name>",
    "nexgen skills update --json", "--approve <name>", "nexgen local status --json", "nexgen local use <name> --json",
    "nexgen local stop --json", "nexgen local list --json", "nexgen local add <name>", "nexgen mcp try", "nexgen mcp promote <name>", "nexgen mcp drop <name>",
    "nexgen mcp check --json", "nexgen skills sync", "nexgen skills index", "nexgen skills adopt",
    "nexgen stack down", "nexgen import --from <cli>", "nexgen vault quarantine",
    "nexgen config authoritative_remote",
    "nexgen doctor --fix --dry-run --json", "nexgen secret status --json", "nexgen secret list --json",
    "nexgen skill add", "nexgen skill remove", "nexgen vault map --json", "nexgen info --json",
    "nexgen mcp plan --inside --json", "nexgen mcp exposure <name> eager|lazy --dry-run --json",
    "nexgen pull", "nexgen vault publish", "nexgen modules set", "nexgen stack up",
    "nexgen init --memory local", "nexgen memory status --json",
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
    body = body.replace("\\|", "|")  # a pipe inside a markdown table cell is escaped

    for command in COMMANDS:
        assert command in body, command


def _leaf_options(tokens: list[str]) -> set[str] | None:
    """The flags the real parser accepts for the verbs at the start of `tokens`, or None if a verb is unknown."""
    import argparse
    import contextlib
    import io

    from nexgen_core.cli import build_parser, main

    if tokens[0] == "update":  # the verb forwards its flags to the updater's own parser
        from nexgen_core.updater import build_parser as updater_parser

        return {o for a in updater_parser()._actions for o in a.option_strings}
    if tokens[0] == "local":  # the lane has its own parser: ask it
        if len(tokens) < 2:
            return set()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                main(["local", tokens[1], "--help"])
            except SystemExit as stop:
                if stop.code not in (0, None):
                    return None
        return set(re.findall(r"--[a-z][a-z-]*", out.getvalue()))
    parser = build_parser()
    for token in tokens:
        subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
        if not subs or token not in subs[0].choices:
            break
        parser = subs[0].choices[token]
    if parser.prog == "nexgen":
        return None
    return {o for a in parser._actions for o in a.option_strings}


def test_every_command_the_skill_cites_exists_in_the_merged_parser():
    _, body = _frontmatter()
    body = body.replace("\\|", "|")
    cited = re.findall(r"`(nexgen [^`]+)`", body)
    assert len(cited) >= 20

    for command in cited:
        command = re.sub(r"\(.*?\)", "", command)
        tokens = [t for t in command.split()[1:] if not t.startswith("<") and t != "..." and "|" not in t]
        verbs = [t for t in tokens if not t.startswith("-")]
        flags = [t for t in tokens if t.startswith("--")]
        options = _leaf_options(verbs)
        assert options is not None, f"the skill cites '{command}' but the parser has no such verb"
        for flag in flags:
            assert flag in options, f"the skill cites '{command}' but the verb has no {flag}"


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


def test_the_table_cites_the_final_names_and_the_three_common_words():
    _, body = _frontmatter()
    body = body.replace("\\|", "|")

    for command in ("nexgen secret status --json", "nexgen vault push --dry-run --json",
                    "nexgen vault groom apply --yes --json", "nexgen sync --dry-run --json", "--no-sync"):
        assert command in body, command
    for old in ("nexgen skill list", "nexgen skill target", "vault-push", "agent-sync", "skills-sync"):
        assert old not in body, old


def test_the_shipped_doctor_and_update_skills_use_the_current_output_and_names():
    skills = ENGINE / "agent-universal-layer" / "skills"
    doctor = (skills / "nexgen-doctor" / "SKILL.md").read_text(encoding="utf-8")
    update = (skills / "nexgen-update" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2]

    assert "To fix" in doctor and "--verbose" in doctor and "Why:" in doctor and "Fix:" in doctor
    assert "agent-doctor" not in doctor
    assert "nexgen update --check --json" in update and "--dry-run" in update
    for old in ("vault-push", "nexgen-update", "agent-sync"):
        assert old not in update, old


def test_the_pages_that_propose_the_team_hand_the_cards_to_orca():
    _, body = _frontmatter()
    pages = [body] + [(ENGINE.parent / "docs" / page).read_text(encoding="utf-8")
                      for page in ("daily-use.md", "it/daily-use.md")]

    for text in pages:
        assert "nexgen team offer --run" in text
        assert "`nexgen team offer`" not in text  # without --run it only prints the commands


def test_the_daily_pages_have_a_line_for_every_command_a_bot_can_run_now():
    wanted = ["mcp try", "mcp promote", "mcp drop", "mcp check", "skills sync", "skills index", "skills adopt",
              "stack down", "import --from", "vault quarantine", "config authoritative_remote"]
    for page in ("daily-use.md", "it/daily-use.md"):
        rows = [line for line in (ENGINE.parent / "docs" / page).read_text(encoding="utf-8").splitlines()
                if line.startswith("|")]
        for command in wanted:
            assert any(f"nexgen {command}" in row for row in rows), f"{page}: {command}"
