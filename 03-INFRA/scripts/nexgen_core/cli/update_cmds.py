"""The command line of `nexgen skills update` and `nexgen mcp update`: one verb, no questions, JSON on request.

One job: parse the options both commands share, run `thirdparty_update`, and print its summary as plain
lines or as JSON. It never reads the keyboard: a person at a terminal and a bot in a chat run the same
command, and the JSON is valid on every path, including the ones that fail.
"""
from __future__ import annotations

import contextlib
import json
import sys

from nexgen_core import thirdparty_summary as summary
from nexgen_core.i18n import t

EXIT_USAGE = 2


def register_update(sub, scope: str) -> None:
    """Adds `update` (and the older `bump`, hidden: it is the same command) to `skill` or `mcp`."""
    # One whole sentence per scope: a noun slotted into one sentence reads wrong in languages that inflect it.
    update_help = (t("Update the third-party skills that are safe to move, and say what happened") if scope == "skill"
                   else t("Update the third-party MCP servers that are safe to move, and say what happened"))
    for verb, help_text in (("update", update_help),
                            ("bump", None)):
        kwargs = {"help": help_text} if help_text else {}
        parser = sub.add_parser(verb, **kwargs)
        parser.add_argument("names", nargs="*", help=t("Only these items (default: all)"))
        parser.add_argument("--check", "--dry-run", dest="check", action="store_true", help=t("Only look: write nothing, apply nothing"))
        parser.add_argument("--json", action="store_true", help=t("Machine-readable summary"))
        parser.add_argument("--approve", action="append", default=[], metavar="NAME",
                            help=t("Also apply this held item, after a person said yes (repeatable)"))
        parser.add_argument("--undo", action="append", default=[], metavar="NAME",
                            help=t("Take this item back to the version it had before its last update (repeatable)"))
        parser.add_argument("--show", metavar="NAME",
                            help=t("Print what would change for this item (versions, files, lines, the text of the change) and stop"))
        parser.add_argument("--by", metavar="WHO", help=t("Who said yes (default: the account running this)"))
        parser.set_defaults(func=lambda args, scope=scope: run(args, scope))


def _failure(note: str, code: int) -> tuple[dict, int]:
    """The summary of a run that could not happen: same shape, `ok` false, the reason in `notes`."""
    run = summary.empty()
    run["ok"] = False
    run["notes"].append(note)
    return run, code


def _execute(args, scope: str) -> tuple[dict, int]:
    from nexgen_core import thirdparty_update
    from nexgen_core.lock import EXIT_BUSY_MANUAL, LockTimeoutError

    try:
        if args.show:
            from nexgen_core import thirdparty_show

            return thirdparty_show.show(scope=scope, name=args.show), 0
        if args.undo:
            from nexgen_core import thirdparty_undo

            run = thirdparty_undo.run_undo(scope=scope, names=tuple(args.undo))
            return run, summary.exit_code(run)
        run = thirdparty_update.run_update(scope=scope, names=tuple(args.names), approve=tuple(args.approve),
                                           by=args.by, check=args.check)
        return run, summary.exit_code(run)
    except ValueError as exc:
        return _failure(str(exc), EXIT_USAGE)
    except LockTimeoutError:
        return _failure(t("Another third-party update is already running, retry in a minute."), EXIT_BUSY_MANUAL)
    except Exception as exc:  # noqa: BLE001 - the command reports a failure in its own summary, never a traceback
        return _failure(f"{type(exc).__name__}: {exc}", 1)


def run(args, scope: str) -> int:
    """Run the command; JSON mode keeps every other line of output off stdout."""
    as_json = bool(args.json)
    with contextlib.redirect_stdout(sys.stderr) if as_json else contextlib.nullcontext():
        result, code = _execute(args, scope)
    if as_json:
        print(json.dumps(result, indent=2))
    elif "diff" in result:
        from nexgen_core import thirdparty_show

        print(thirdparty_show.render(result))
    else:
        print(summary.render(result))
    return code
