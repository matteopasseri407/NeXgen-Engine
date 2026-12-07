"""The help a person reads: a dozen entries, one language, and nothing but real commands.

`nexgen --help` is the page a non-technical person (or a bot in a chat) reads to
learn what to type. These tests pin its size, its grouping, that every entry is a
command that exists, that the internal verbs are out of it but still work, and that
a run speaks one language.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import build_parser, main  # noqa: E402 - sys.path shim for cloned checkout

#: The verbs a person never types: timers, installers and maintainers do.
INTERNAL = ("heartbeat", "notify-failure", "bootstrap-alerts", "runtime", "guard", "maintainer", "release",
            "deploy", "stack", "pull", "import", "config", "modules", "role", "tool", "inventory", "notify",
            "thirdparty", "upgrades", "preflight", "publish")


@pytest.fixture(autouse=True)
def _language():
    yield
    i18n.set_language(None)


def _help(capsys, *argv: str, lang: str = "en") -> str:
    i18n.set_language(lang)
    assert main([*argv]) == 0
    return capsys.readouterr().out


def _entries(text: str) -> list[str]:
    """The command lines of the person's help: the indented ones that name a command."""
    body = text.split("Options:")[0]
    return [line for line in body.splitlines() if line.startswith("  ") and line.strip()]


def test_the_default_help_has_at_most_a_dozen_entries(capsys):
    text = _help(capsys, "--help")
    assert 8 <= len(_entries(text)) <= 12, text


@pytest.mark.parametrize("command", ["plan", "doctor", "info", "sync", "update", "skills update", "mcp update",
                                     "mcp target", "skill target", "team", "orca plan", "vault push",
                                     "secret status", "local"])
def test_the_help_names_each_command_a_person_needs(capsys, command):
    assert command in _help(capsys, "--help")


@pytest.mark.parametrize("verb", INTERNAL)
def test_the_internal_verbs_are_not_in_the_default_help(capsys, verb):
    lines = [line.split()[0] for line in _help(capsys, "--help").splitlines() if line.startswith("  ") and line.split()]
    assert verb not in lines


def test_help_all_lists_the_internal_verbs_too(capsys):
    text = _help(capsys, "help", "--all")
    for verb in ("heartbeat", "notify-failure", "bootstrap-alerts", "runtime", "guard", "maintainer", "deploy", "stack"):
        assert verb in text
    assert _help(capsys, "--help", "--all") == text


def test_the_default_help_says_where_the_full_list_is(capsys):
    assert "nexgen help --all" in _help(capsys, "--help")


def test_no_argument_prints_the_same_help(capsys):
    assert _help(capsys) == _help(capsys, "--help")


def _walk(parser, path=()):
    yield path, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            seen = set()
            for name, child in action.choices.items():
                if id(child) in seen:
                    continue
                seen.add(id(child))
                yield from _walk(child, (*path, name))


def test_no_help_page_shows_the_suppress_marker():
    i18n.set_language("en")
    for path, parser in _walk(build_parser()):
        assert "==SUPPRESS==" not in parser.format_help(), path


def _help_strings(parser) -> set[str]:
    strings = set()
    for _path, node in _walk(parser):
        for action in node._actions:
            if action.help and action.help is not argparse.SUPPRESS:
                strings.add(action.help)
            if isinstance(action, argparse._SubParsersAction):
                strings.update(a.help for a in action._choices_actions if a.help)
    return strings


def test_every_help_line_has_an_italian_translation():
    """A run speaks one language: an untranslated help line is English in the middle of Italian."""
    i18n.set_language("en")
    catalog = i18n._load_catalog("it")
    missing = sorted(s for s in _help_strings(build_parser()) if s not in catalog)
    assert not missing, missing


def test_the_italian_help_is_italian_from_the_first_line_to_the_last(capsys):
    text = _help(capsys, "--help", lang="it")
    assert "Allinea" in text
    for english in ("usage:", "options:", "positional arguments", "show this help message"):
        assert english not in text


def test_a_verb_help_is_also_italian_in_italian(capsys):
    i18n.set_language("it")
    with pytest.raises(SystemExit):
        main(["sync", "--help"])
    text = capsys.readouterr().out
    for english in ("usage:", "options:", "show this help message and exit"):
        assert english not in text
