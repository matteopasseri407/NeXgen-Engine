"""The public pages say only what the engine does today.

A page that tells a person to run `nexgen foo` when there is no `foo` costs them
the first minute of the product, and a page that still talks about something
the engine removed costs them the second. This test reads the README, `INIT.md`,
the contributor and security pages, everything under `docs/`, and the skills the
engine ships, and fails on two things:

- a `nexgen ...` command in a code block whose verb the parser does not have, or
  whose option the verb does not take;
- a retired name, outside the pages that are history on purpose.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
REPO = SCRIPTS_DIR.parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import updater  # noqa: E402
from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_local.cli import build_parser as lane_parser  # noqa: E402

SKILLS = REPO / "03-INFRA" / "agent-universal-layer" / "skills"

#: Pages a person or a bot reads: the repository's front pages, the docs, and the shipped skills.
PAGES = sorted(
    [REPO / name for name in (
        "README.md", "README.it.md", "INIT.md", "CONTRIBUTING.md", "CONTRIBUTING.it.md", "SECURITY.md", "SECURITY.it.md",
    )]
    + list((REPO / "docs").rglob("*.md"))
    + list(SKILLS.glob("*/SKILL.md"))
    + [SKILLS / "skills.manifest.yaml.example"]
)

#: The runbooks and maps under 03-INFRA that an agent loads on demand (the skills and the test fixtures are
#: covered above or are not pages).
INFRA_PAGES = sorted(
    p for p in (REPO / "03-INFRA").rglob("*.md")
    if "skills" not in p.relative_to(REPO / "03-INFRA").parts
    and "tests" not in p.parts and "node_modules" not in p.parts and not p.parent.name.endswith(".egg-info")
)
PAGES = PAGES + [page for page in INFRA_PAGES if page not in PAGES]

#: Launchers the engine still installs as aliases (`shims.py`, `LEGACY_ALIASES`), each with the command a page must show
#: instead. An alias is not a retired name, but a page names the new command: the old one is only kept for muscle
#: memory and for scripts people already wrote. `vault-groom`, `vault-map` and `nexgen-update` are also skill names,
#: so they are not in this list.
ALIAS_TO_NEW = {
    "agent-sync": "nexgen sync", "agent-doctor": "nexgen doctor", "vault-push": "nexgen vault push",
    "agent-now": "nexgen tool now", "agent-open-folder": "nexgen tool open", "nexgen-local": "nexgen local",
    "skills-sync": "nexgen skill", "agent-skill": "nexgen skill", "firecrawl-local": "the firecrawl_* MCP tools",
    "vault-ocr-local": "the ocr_* MCP tools",
}

#: `nexgen local ...` has its own parser (it lives outside the main one) and `update` hands its flags on:
#: both are read from the parser that owns them, not from a list kept here.

#: What the engine removed. A page names one only in a history it labels as history, listed here.
#: OpenClaw and DeepSeek Harness (`dsh`) are served CLIs again, so their names are fine. What was removed with
#: OpenClaw (its verb, guard plugin, ACP bridge, adoption, squad, council seat, quotas, Telegram) is not.
RETIRED = {
    "OpenClaw's own tooling": (
        r"nexgen openclaw|openclaw[ -](?:setup|adopt|doctor|gateway|squad|plugin|guardrail|acp|bridge|companion|node)"
        r"|hooks/openclaw|\bacpx\b|acp bridge|grokbot"
    ),
    "Telegram as a channel": r"telegram",
    "sup": r"\bsup\b",
    "dsh as a Council seat or supervisor": r"dsh (?:seat|supervis)|supervis[a-z]* (?:adapter|dsh)|seat_dsh",
    "fallback chain": r"fallback chains?|catene? di ripiego",
    "CDP": r"\bCDP\b",
    "agent-chrome": r"agent-chrome",
    "bump": r"(?:skills?|mcp|thirdparty|nexgen)\s+bump\b",
    "skills-sync": r"skills-sync",
}
#: page (relative to the repository) -> the retired names it may still mention, each with the reason.
HISTORY: dict[str, dict[str, str]] = {
    "docs/codebase-map.md": {"skills-sync": "generated: lists the script files that exist, skills-sync.py among them"},
    "docs/it/codebase-map.md": {"skills-sync": "generated: lists the script files that exist, skills-sync.py among them"},
    "docs/browser.md": {"agent-chrome": "tells a person who used the removed way what was taken away"},
    "docs/it/browser.md": {"agent-chrome": "tells a person who used the removed way what was taken away"},
}

_BLOCK = re.compile(r"^```[^\n]*\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _commands(text: str) -> list[str]:
    """Every `nexgen ...` line inside a fenced block, with a trailing comment cut off."""
    found = []
    for block in _BLOCK.findall(text):
        for line in block.splitlines():
            line = re.sub(r"^\s*(\$\s*|>\s*)", "", line).strip()
            if line.startswith("nexgen ") and not line.startswith("nexgen-"):
                found.append(re.split(r"\s+#\s", line, maxsplit=1)[0].strip())
    return found


def _options(parser: argparse.ArgumentParser) -> set[str]:
    return set(parser._option_string_actions)


def _check(command: str) -> str | None:
    """Why this command does not exist, or None when it does."""
    words = command.split()[1:]
    parser = build_parser()
    index = 0
    while index < len(words):
        word = words[index]
        if word.startswith(("-", "<", "[", "$", "(", "`", "...")):
            break
        if word == "release":  # maintainers' own parser, delegated before this one
            return None
        if word == "local" and index == 0:
            parser = lane_parser()
            index += 1
            continue
        sub = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
        if sub is None or word not in sub.choices:
            if sub is None:
                break  # a positional of the verb already reached
            return f"no verb '{word}' after '{' '.join(['nexgen', *words[:index]])}'"
        parser = sub.choices[word]
        index += 1
    verb_path = words[:index]
    allowed = _options(updater.build_parser()) if verb_path == ["update"] else _options(parser)
    for word in words[index:]:
        if word.startswith("--") and "=" not in word and word.rstrip(",.;") not in allowed:
            return f"'{' '.join(['nexgen', *verb_path])}' takes no {word}"
        if word.startswith("--") and "=" in word and word.split("=")[0] not in allowed:
            return f"'{' '.join(['nexgen', *verb_path])}' takes no {word.split('=')[0]}"
    return None


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(REPO)))
def test_every_command_a_page_shows_exists(page: Path) -> None:
    wrong = [f"{command}  ->  {why}" for command in _commands(page.read_text(encoding="utf-8")) if (why := _check(command))]
    assert not wrong, f"{page.relative_to(REPO)} shows commands the engine does not have:\n  " + "\n  ".join(wrong)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(REPO)))
def test_no_page_names_something_the_engine_removed(page: Path) -> None:
    allowed = set(HISTORY.get(str(page.relative_to(REPO)).replace("\\", "/"), {}))
    text = page.read_text(encoding="utf-8")
    hits = [name for name, pattern in RETIRED.items() if name not in allowed and re.search(pattern, text, re.IGNORECASE if name != "CDP" else 0)]
    assert not hits, f"{page.relative_to(REPO)} still names removed things: {hits}"


def test_the_checker_catches_what_it_is_for() -> None:
    assert _check("nexgen doctor --json") is None
    assert _check("nexgen skills update --check --json") is None
    assert _check("nexgen update --yes --json") is None
    assert _check("nexgen local use qwen --json") is None
    assert _check("nexgen vault push -m msg") is None
    assert _check("nexgen frobnicate") is not None
    assert _check("nexgen mcp frobnicate") is not None
    assert _check("nexgen doctor --frobnicate") is not None
    assert _check("nexgen local explode") is not None
    assert _commands("text\n```bash\nnexgen plan  # look\n$ nexgen doctor\n```\nnexgen nope\n") == ["nexgen plan", "nexgen doctor"]


@pytest.mark.parametrize("page", [REPO / "CONTRIBUTING.md", REPO / "CONTRIBUTING.it.md"], ids=lambda p: p.name)
def test_the_owner_table_names_files_that_exist(page: Path) -> None:
    """A contributor follows the table to the module and to its tests; a moved file must not leave a dead row."""
    text = page.read_text(encoding="utf-8")
    tests = REPO / "03-INFRA" / "agent-universal-layer" / "tests"
    missing = []
    for path in set(re.findall(r"`((?:nexgen_core|nexgen_local)/[\w/]+\.py)`", text)):
        if not (SCRIPTS_DIR / path).is_file():
            missing.append(path)
    for pattern in set(re.findall(r"`(test_[\w*]+\.py)`", text)):
        if not list(tests.glob(pattern)):
            missing.append(pattern)
    assert not missing, f"{page.name} points at files that are not there: {sorted(missing)}"


@pytest.mark.parametrize("page", INFRA_PAGES, ids=lambda p: str(p.relative_to(REPO)))
def test_an_infra_page_shows_the_new_command_not_an_old_launcher_name(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    old = [f"{name} (use {new})" for name, new in ALIAS_TO_NEW.items() if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)]
    assert not old, f"{page.relative_to(REPO)} names old launchers: {old}"


@pytest.mark.parametrize("page", INFRA_PAGES, ids=lambda p: str(p.relative_to(REPO)))
def test_every_inline_nexgen_command_an_infra_page_cites_exists(page: Path) -> None:
    shown = set(re.findall(r"`(nexgen [a-z][^`]*)`", page.read_text(encoding="utf-8")))
    wrong = [f"{c}  ->  {why}" for c in sorted(shown) if (why := _check(re.split(r"\s+#\s", c)[0].strip()))]
    assert not wrong, f"{page.relative_to(REPO)} cites commands the engine does not have: " + "; ".join(wrong)


def test_every_launcher_the_alias_table_names_is_one_the_engine_installs() -> None:
    from nexgen_core import shims

    installed = set(shims.LEGACY_ALIASES)
    assert {n for n in ALIAS_TO_NEW if n not in {"firecrawl-local", "vault-ocr-local"}} <= installed
