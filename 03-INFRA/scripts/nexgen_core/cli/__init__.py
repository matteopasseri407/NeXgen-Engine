#!/usr/bin/env python3
"""The engine's single entry point: `nexgen`.

There used to be thirteen separate commands with names inherited from
different versions. Now there's one verb for everything a person might ask
for, and the old names keep working as aliases, because an already-installed
machine invokes them by path and breaking them means breaking it mid-update.

The verb groups live in separate modules and register here. Adding a command
means adding a line in a module, not touching this file.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import __version__  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.console import use_utf8  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core import uninstall  # noqa: E402 - sys.path shim for cloned checkout

# A removal cut while it took the engine's libraries away is finished before anything below asks for them.
if __name__ == "__main__" and sys.argv[1:2] == ["uninstall"] and uninstall.cut_short():
    use_utf8()
    raise SystemExit(uninstall.finish(sys.argv[2:]))

from nexgen_core.cli import conventions, help_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import browser_cmds, deploy_cmds, engine, local_cmds, maintainer_cmds, module_cmds, nightly_cmds, orca_cmds, role_cmds, secret_cmds, skill_cmds, space_cmds, stack_cmds, team_cmds, tool_cmds, vault_cmds  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import memory_cmds  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import set_language, t  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.update_channel import DEFAULT_CHANNEL, read_channel, short_head  # noqa: E402 - sys.path shim for cloned checkout

#: The verb groups, in the order they appear in the help text.
GROUPS = (engine, vault_cmds, skill_cmds, stack_cmds, deploy_cmds, module_cmds, tool_cmds, role_cmds, team_cmds, orca_cmds, nightly_cmds, secret_cmds, space_cmds, local_cmds, maintainer_cmds, browser_cmds, memory_cmds, uninstall)


def _version_footer() -> str:
    """The channel behind `nexgen --version`, with its commit when it is a moving one.

    Never raises: a version banner is not a place where a missing repository or
    an unreadable state file can be allowed to break the command.
    """
    try:
        from nexgen_core.paths import resolve_engine_root, resolve_state_dir

        channel = read_channel(resolve_state_dir())
        if channel == DEFAULT_CHANNEL:
            return f" ({channel})"
        sha = short_head(resolve_engine_root().parent)
        return f" ({channel} {sha})" if sha else f" ({channel})"
    except Exception:  # nexgen: allow reason="a version banner never fails a command: the caller gets the plain version instead"
        return ""


class _CommandParser(argparse.ArgumentParser):
    """Every command's parser: a wrong verb is answered with the verbs that exist, never the retired ones."""

    def _check_value(self, action, value) -> None:
        if not isinstance(action, argparse._SubParsersAction):  # noqa: SLF001 - argparse has no public hook
            super()._check_value(action, value)
        elif value not in action.choices:
            shown = ", ".join(name for name, child in action.choices.items() if not getattr(child, "retired", False))
            message = argparse._("invalid choice: %(value)r (choose from %(choices)s)")  # type: ignore[attr-defined]
            raise argparse.ArgumentError(action, message % {"value": value, "choices": shown})


class _RootParser(_CommandParser):
    """The root parser prints the person's help page, not argparse's flat list of every verb."""

    def format_help(self) -> str:
        return help_text.render(self)


def build_parser() -> argparse.ArgumentParser:
    parser = _RootParser(
        prog="nexgen",
        description=t("NeXgen Engine — keeps your machines and your assistants aligned."),
    )
    # The language comes from the system. This forces it, for anyone working
    # on a machine set up in someone else's language, or who wants the source.
    parser.add_argument(
        "--lang", metavar="CODE", default=None,
        help=t("Force the language of the messages (for example: it, en)"),
    )
    parser.add_argument(
        "--version", action="version", version=f"NeXgen Engine {__version__}{_version_footer()}",
        help=t("Show the engine version and exit"),
    )
    sub = parser.add_subparsers(dest="command", metavar="command", parser_class=_CommandParser)
    for group in GROUPS:
        group.register(sub)
    return parser


def _print_help(argv: list[str]) -> int:
    """`nexgen`, `--help`, `help`, `help --all` and `help <verb>`: the person's page, the full list, or one verb's page."""
    rest = [a for a in argv[1:] if a not in ("-h", "--help")]
    if "--all" in rest:
        print(help_text.render(build_parser(), show_all=True), end="")
        return 0
    if rest and argv[0] == "help":
        return _run_cli([*rest, "--help"])
    print(help_text.render(build_parser()), end="")
    return 0


def _run_cli(argv: list[str]) -> int:
    with help_text.argparse_in_catalog():
        return _dispatch(argv)


def _leaf_parser(parser: argparse.ArgumentParser, argv: list[str]) -> argparse.ArgumentParser:
    """The parser of the deepest command named in `argv`: the one whose options the person typed."""
    for action in parser._actions:  # noqa: SLF001 - argparse offers no public way to reach the sub-parsers
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            for i, word in enumerate(argv):
                if word in action.choices:
                    return _leaf_parser(action.choices[word], argv[i + 1:])
    return parser


def _unknown_options(parser: argparse.ArgumentParser, argv: list[str], extra: list[str]) -> int | None:
    """Exit code 2 naming the option when it is not one a forwarding command owns; None when the command forwards it."""
    import difflib

    leaf = _leaf_parser(parser, argv)
    if tuple(leaf.prog.split()[1:]) in conventions.FORWARDS:
        return None
    known = sorted(opt for action in leaf._actions for opt in action.option_strings)  # noqa: SLF001
    for word in extra:
        name = word.split("=", 1)[0]
        print(f"{leaf.prog}: " + t("error: unrecognized option {option}", option=name), file=sys.stderr)
        close = difflib.get_close_matches(name, known, n=1, cutoff=0.6) if word.startswith("-") else []
        if close:
            print(t("Did you mean {option}?", option=close[0]), file=sys.stderr)
        print(t("Run '{command} --help' to see the options it has.", command=leaf.prog), file=sys.stderr)
        return 2
    return None


def _dispatch(argv: list[str]) -> int:
    # A `--lang` before the verb is the same command as without it: neither the
    # lane nor the release flow sees this flag, and the `release` subparser
    # here has no `func` (it exists for the help text only), so without peeling
    # it the dispatcher printed the help and exited 0 having run nothing.
    if argv and argv[0].startswith("--lang="):
        set_language(argv[0].split("=", 1)[1])
        argv = argv[1:]
    elif len(argv) > 1 and argv[0] == "--lang":
        set_language(argv[1])
        argv = argv[2:]
    if argv and argv[0] in ("help", "-h", "--help"):
        return _print_help(argv)
    # The lane has its own argparse: delegating before this parser keeps its
    # flags (and its --help) intact instead of round-tripping through
    # REMAINDER, which swallows optionals.
    if argv and argv[0] == "local":
        return local_cmds.dispatch(argv[1:])
    if argv and argv[0] == "secrets-legacy":  # the old name `nexgen-secrets`: the Vault's own manager wins
        from nexgen_core.secrets_store import legacy

        return legacy.dispatch(argv[1:])
    if argv and argv[0] == "release":
        from nexgen_core.release import main as release_main

        return release_main(argv[1:])
    parser = build_parser()
    # Arguments meant for a subcommand are not this parser's business: it
    # collects them and hands them off intact to whoever forwards them.
    # Parsing them here would mean rejecting every flag the subcommand adds.
    args, passthrough = parser.parse_known_args(argv)
    args.passthrough = passthrough
    if passthrough and not getattr(getattr(args, "func", None), "accepts_anything", False):
        refused = _unknown_options(parser, argv, passthrough)
        if refused is not None:
            return refused
    if getattr(args, "lang", None):
        set_language(args.lang)

    if not getattr(args, "command", None):
        return _print_help([])

    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return 0
    return func(args)


def main(argv: list[str] | None = None) -> int:
    """Entry point, with a safety net: an error never prints a traceback.

    The streams are UTF-8 before anything prints: the line a session start reads
    is decoded by the hook that spawned this command, and a `·` written in the
    console's own code page is not the character the hook is looking at.
    """
    use_utf8()
    if argv is None:
        argv = sys.argv[1:]
    from nexgen_core.bootstrap_runtime import heal_running_environment

    healed = heal_running_environment(argv, entry=str(Path(__file__).resolve()))
    if healed is not None:
        return healed
    try:
        return _run_cli(argv)
    except KeyboardInterrupt:
        print("\n" + t("Interrupted."), file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI reports, never raises
        if "--json" in argv:
            from nexgen_core.cli import machine_out

            machine_out.emit(machine_out.failure(
                str(exc), t("Run 'nexgen doctor' to check the machine, and retry."),
            ))
            return 1
        print(t("Unexpected error: {error}", error=exc), file=sys.stderr)
        print(t("Run 'nexgen doctor' to check the machine, and retry."), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
