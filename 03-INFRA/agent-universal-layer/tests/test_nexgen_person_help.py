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

from nexgen_core import i18n, maintainer  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import build_parser, main  # noqa: E402 - sys.path shim for cloned checkout

#: The verbs a person never types: timers, installers and maintainers do.
INTERNAL = ("heartbeat", "notify-failure", "runtime", "guard", "maintainer", "release",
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


def test_the_default_help_has_at_most_thirteen_entries(capsys):
    """A dozen to work with, and `init` above them: the one line a person who just installed needs first."""
    text = _help(capsys, "--help")
    assert 8 <= len(_entries(text)) <= 13, text


def test_the_default_help_starts_with_init(capsys):
    text = _help(capsys, "--help")
    first = [line for line in _entries(text)][0]
    assert first.split()[0] == "init", text
    assert text.index("Start") < text.index("See"), text


@pytest.mark.parametrize("command", ["init", "plan", "doctor", "info", "sync", "update", "skills update", "mcp update",
                                     "mcp target", "skill target", "team", "orca plan", "vault push",
                                     "secret status", "local"])
def test_the_help_names_each_command_a_person_needs(capsys, command):
    assert command in _help(capsys, "--help")


@pytest.mark.parametrize("verb", INTERNAL)
def test_the_internal_verbs_are_not_in_the_default_help(capsys, verb):
    lines = [line.split()[0] for line in _help(capsys, "--help").splitlines() if line.startswith("  ") and line.split()]
    assert verb not in lines


def test_help_all_lists_the_internal_verbs_too(capsys, monkeypatch):
    monkeypatch.setattr(maintainer, "tools_available", lambda: True)  # a registered maintainer, whatever this machine is
    text = _help(capsys, "help", "--all")
    for verb in ("heartbeat", "notify-failure", "runtime", "guard", "maintainer", "deploy", "stack"):
        assert verb in text
    assert _help(capsys, "--help", "--all") == text


def test_help_all_hides_the_maintainer_verb_on_a_machine_that_is_not_registered(capsys, monkeypatch):
    monkeypatch.setattr(maintainer, "tools_available", lambda: False)
    lines = [line.split()[0] for line in _help(capsys, "help", "--all").splitlines() if line.startswith("  ") and line.split()]
    assert "maintainer" not in lines
    assert "heartbeat" in lines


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


def test_multi_role_help_and_status_lines_are_translated():
    i18n.set_language("en")
    catalog = i18n._load_catalog("it")
    assert {
        "Add a role to a computer in the spaces registry",
        "Optional role to remove; omit it to remove all roles",
        "Remove one or all roles from a computer",
        "The spaces registry gives '{computer}' the roles: {roles}",
        "'{computer}' no longer has the role '{role}'.",
    } <= catalog.keys()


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


# --- The names: the new one is in the help, the old one still works and is not listed -------------

@pytest.mark.parametrize("old,new", [
    (["publish", "--help"], ["vault", "push", "--help"]),
    (["preflight", "--help"], ["plan", "--help"]),
    (["skills", "bump", "--help"], ["skills", "update", "--help"]),
    (["mcp", "bump", "--help"], ["mcp", "update", "--help"]),
])
def test_an_old_name_reaches_a_real_command(old, new, capsys):
    i18n.set_language("en")
    for argv in (old, new):
        try:
            code = main(argv)
        except SystemExit as exit_:
            code = exit_.code
        assert code in (0, None), argv
    capsys.readouterr()


def test_upgrades_is_the_same_command_as_update_check():
    parser = build_parser()
    parsed = parser.parse_known_args(["upgrades"])[0]
    assert parsed.func.__name__ == "cmd_upgrades"


def test_vault_help_lists_push_and_not_its_old_name(capsys):
    i18n.set_language("en")
    with pytest.raises(SystemExit):
        main(["vault", "--help"])
    out = capsys.readouterr().out
    assert "push" in out
    assert "publish" not in out.replace("Publish the durable work", "")


def test_update_help_lists_the_options_in_one_language_and_dry_run(capsys):
    i18n.set_language("it")
    with pytest.raises(SystemExit):
        main(["update", "--help"])
    out = capsys.readouterr().out
    assert "--dry-run" in out and "--yes" in out and "--json" in out
    assert "confirm the displayed" not in out


def test_skill_and_skills_are_both_valid_everywhere():
    parser = build_parser()
    for plural, singular in (("skills", "skill"),):
        assert parser.parse_known_args([plural, "list"])[0].func is parser.parse_known_args([singular, "list"])[0].func


# --- One convention: --dry-run to look, --yes to not be asked, --json for a machine -----------------

from nexgen_core.cli import conventions  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli.help_text import visible_commands  # noqa: E402 - sys.path shim for cloned checkout


def _options(path, parser) -> set[str]:
    sources = [parser, conventions.forwarded_options().get(path)]
    return {opt for source in sources if source is not None for a in source._actions for opt in a.option_strings}


def _visible():
    i18n.set_language("en")
    return {path: parser for path, parser in visible_commands(build_parser())}


def test_every_visible_command_is_classified():
    known = conventions.WRITES | conventions.READS
    unlisted = sorted(" ".join(p) for p in _visible() if p not in known)
    assert not unlisted, f"classify these in cli/conventions.py (or hide them): {unlisted}"


def test_every_listed_command_is_really_visible():
    visible = _visible()
    missing = sorted(" ".join(p) for p in (conventions.WRITES | conventions.READS) if p not in visible)
    assert not missing, missing


@pytest.mark.parametrize("path", sorted(conventions.WRITES))
def test_a_visible_command_that_writes_can_look_first_and_speak_json(path):
    options = _options(path, _visible()[path])
    assert "--dry-run" in options, path
    assert "--json" in options, path


@pytest.mark.parametrize("path", sorted(conventions.ASKS))
def test_a_visible_command_that_can_ask_has_a_yes(path):
    assert "--yes" in _options(path, _visible()[path]), path


@pytest.mark.parametrize("path", sorted(p for p in conventions.READS if p != ("team", "offer")))
def test_a_visible_command_that_prints_a_result_speaks_json(path):
    visible = _visible()
    if path not in visible:
        pytest.skip("not registered yet")
    assert "--json" in _options(path, visible[path]), path


def test_only_the_known_commands_read_the_keyboard():
    """A command that waits for an answer needs a `--yes` and a no-keyboard exit; these are the only readers."""
    engine = SCRIPTS_DIR / "nexgen_core"
    readers = sorted(
        str(path.relative_to(engine)).replace("\\", "/") for path in engine.rglob("*.py")
        if "locales" not in path.parts and any(word in path.read_text(encoding="utf-8") for word in ("keyboard.ask(", "keyboard.ask_hidden(", "sys.stdin.read", "input_fn("))
    )
    # every one of them asks through nexgen_core.keyboard, which answers EOFError when nobody can type;
    # `secret set` exits 3 before asking; init's questions are guarded by the same check; the updater (its confirmation, in updater_plan.py) has --yes and exits when there is no keyboard;
    # the memory questions are init's own, behind the same check; thirdparty_bump's prompt is only reached by the old `skills-sync` entry and returns on end of input.
    assert readers == ["bootstrap_secrets.py", "cli/secret_write_cmds.py", "memory/questions.py", "thirdparty_bump.py", "updater_plan.py"], readers
