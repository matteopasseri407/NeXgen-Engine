"""The page `nexgen --help` prints: a dozen commands in groups, and `nexgen help --all` for the rest.

One job: say, in the reader's language and in plain words, which commands a person (or a bot in a
chat) types. The verbs that timers, installers and maintainers call keep working and keep their own
`--help`; they are only left off this page. The words argparse prints itself ("usage:", "options:")
are put through the same catalog, so one run never mixes two languages.
"""
from __future__ import annotations

import argparse
import contextlib
import re

from nexgen_core.i18n import t

#: Python's argparse prints these in English whatever the language; the catalog answers for them.
_ARGPARSE_WORDS = (
    "usage: ", "positional arguments", "options", "show this help message and exit",
    "the following arguments are required: %s", "unrecognized arguments: %s",
    "invalid choice: %(value)r (choose from %(choices)s)", "expected one argument",
    "ambiguous option: %(option)s could match %(matches)s", "show program's version number and exit",
)


@contextlib.contextmanager
def argparse_in_catalog():
    """Route argparse's own words through the catalog for the length of one command, then put them back.

    Scoped on purpose: argparse reads its words from a module global, and a command run in-process (a test, a
    hook) must not leave the next one speaking a language it did not ask for.
    """
    original = argparse._  # type: ignore[attr-defined]
    argparse._ = lambda message: t(message) if message in _ARGPARSE_WORDS else original(message)  # type: ignore[attr-defined]
    try:
        yield
    finally:
        argparse._ = original  # type: ignore[attr-defined]


def person_groups() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    """The commands a person types, by what they want to do."""
    return (
        (t("Start"), (
            ("init | uninstall", t("Set this machine up, or remove NeXgen from it (uninstall shows first, --yes does it)")),
        )),
        (t("See"), (
            ("plan", t("Show what sync would change, without changing anything")),
            ("doctor", t("Tell me if something is wrong, and how to fix it")),
            ("info", t("Show what this machine has")),
        )),
        (t("Align"), (
            ("sync", t("Align this machine with the Vault now")),
        )),
        (t("Update"), (
            ("update", t("Update the engine (look first with --check)")),
            ("skills update | mcp update", t("Move third-party skills or MCP servers to their newest safe version")),
        )),
        (t("Switch on and off"), (
            ("mcp target | skill target", t("Turn a server or a skill on or off for one assistant")),
        )),
        (t("Team and Orca"), (
            ("team plan | team offer", t("See the team of bots here, and propose the missing ones")),
            ("orca plan | orca clean", t("Prepare Orca on this machine, or close what finished work left running")),
        )),
        (t("Vault and keys"), (
            ("vault push", t("Publish the work saved in the Vault")),
            ("secret status | list | set | remove", t("See which keys are missing or stored by name, or store one at this keyboard")),
        )),
        (t("Local models"), (
            ("local", t("Local models, only if you use them")),
        )),
    )


def _columns(rows: list[tuple[str, str]]) -> list[str]:
    width = max(len(name) for name, _ in rows)
    return [f"  {name.ljust(width)}  {text}" for name, text in rows]


def render(parser: argparse.ArgumentParser, show_all: bool = False) -> str:
    """The whole page, as text."""
    lines = [t("usage: nexgen <command> [options]"), "", parser.description or "", ""]
    if show_all:
        lines += [t("Every command, for whoever works on the engine itself:"), ""]
        lines += _columns(_every_verb(parser))
    else:
        for title, rows in person_groups():
            lines += [title, *_columns(list(rows)), ""]
        lines.pop()
    lines += ["", t("Options:")]
    lines += _columns([
        ("--lang CODE", t("Force the language of the messages (for example: it, en)")),
        ("--version", t("Show the engine version and exit")),
        ("-h, --help", t("show this help message and exit")),
    ])
    lines += ["", t("Everything else still works: 'nexgen help --all' lists it. 'nexgen <command> --help' explains one command.")
              if not show_all else t("'nexgen <command> --help' explains one command.")]
    return "\n".join(lines) + "\n"


def _every_verb(parser: argparse.ArgumentParser) -> list[tuple[str, str]]:
    """Each top-level verb with its own help line, aliases beside the name."""
    rows: list[tuple[str, str]] = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for choice in action._choices_actions:
                rows.append((choice.metavar or choice.dest, choice.help or ""))
    return rows


def visible_commands(root: argparse.ArgumentParser) -> list[tuple[tuple[str, ...], argparse.ArgumentParser]]:
    """Every command a person can reach from the help pages, as (path, parser).

    A verb is visible when the page lists it: the top-level ones are those of `person_groups`, and below a
    visible verb every sub-verb that has a help line (a verb registered without one is hidden, which is how
    `bump` and the old names stay out of the way). `skill` and `skills` are one command, named `skills`.
    """
    top = {alternative.split()[0] for _title, rows in person_groups() for name, _ in rows
           for alternative in name.split("|")} | {"vault", "secret", "skills", "mcp"}
    from nexgen_local.cli import build_parser as lane_parser
    found: list[tuple[tuple[str, ...], argparse.ArgumentParser]] = []

    def walk(parser, path):
        for action in parser._actions:
            if not isinstance(action, argparse._SubParsersAction):
                continue
            listed = {n for a in action._choices_actions for n in re.split(r"[ ()]+", a.metavar or a.dest) if n}
            done: set[int] = set()
            for name, child in action.choices.items():
                if name not in listed or id(child) in done or (not path and name not in top):
                    continue
                done.add(id(child))
                sub = (*path, "skills" if name == "skill" else name)
                walk(child, sub)
                if not any(isinstance(a, argparse._SubParsersAction) for a in child._actions):
                    found.append((sub, child))

    walk(root, ())
    # `local` hands its words to the lane's own parser: its model verbs are the visible commands.
    lane = next(a for a in lane_parser()._actions if isinstance(a, argparse._SubParsersAction))
    found = [item for item in found if item[0] != ("local",)]
    found += [(("local", name), lane.choices[name]) for name in ("status", "use", "stop", "add", "remove", "list")]
    return found
