"""The old subcommands of the manager a Vault used to carry, answered by `nexgen secret` where that is honest.

One job: keep a script that still says `set-host`, `rename`, `doctor`, `get` or `set-oauth` from meeting a bare
"invalid choice". None of them is listed in the help. `set-host` and `rename` do the work; `doctor` points to what
replaced it; `get` and `set-oauth` are refused with the reason and a non-zero code, never an empty answer.
"""
from __future__ import annotations

import argparse

from nexgen_core.cli import machine_out
from nexgen_core.cli.secret_write_cmds import _fail, cmd_secret_set
from nexgen_core.i18n import t
from nexgen_core.secrets_store import layout as store_layout
from nexgen_core.secrets_store import operations
from nexgen_core.secrets_store.age_cli import SecretsError


def cmd_set_host(args) -> int:
    args.this_host = True
    return cmd_secret_set(args)


def cmd_rename(args) -> int:
    try:
        result = operations.rename_value(store_layout.current(), args.old, args.new, dry_run=args.dry_run)
    except SecretsError as exc:
        return _fail(args, str(exc), exc.remedy)
    if args.json:
        machine_out.emit({"ok": True, "changed": not args.dry_run, "dry_run": args.dry_run, **result})
    elif args.dry_run:
        print(t("Would rename {old} to {new}.", old=args.old, new=args.new))
    else:
        print(t("{old} renamed to {new}.", old=args.old, new=args.new))
    return 0


def run_old_doctor(rest: list[str]) -> int:
    """`doctor [--fix]`: the two commands that replaced it, run in turn; the first failure is the answer."""
    from nexgen_core import cli  # looked up at call time: the dispatcher is the one entry point

    print(t("The old doctor is now two commands: `nexgen doctor` and `nexgen secret status`. Running both."))
    first = cli.main(["doctor", *[a for a in rest if a == "--fix"]])
    second = cli.main(["secret", "status"])
    return first or second


def cmd_old_doctor(args) -> int:
    return run_old_doctor(args.rest)


def cmd_get(args) -> int:
    args.json = "--json" in args.rest
    return _fail(args, t("A stored value is never printed: `get` does not exist in the engine's manager."),
                 t("Tools read the key from their environment: it is already there after `nexgen secret set`, "
                   "which also rewrites the runtime file."), 2)


def cmd_set_oauth(args) -> int:
    args.json = "--json" in args.rest
    return _fail(args, t("`set-oauth` is not part of the engine's manager: it belongs to a personal adapter."),
                 t("Use the manager of your own Vault for it, or store the token as a key with `nexgen secret set <NAME>`."), 2)


def register(ssub) -> None:
    """Parsers with no `help`: they answer, and `nexgen secret --help` does not list them."""
    q = ssub.add_parser("set-host")
    q.add_argument("name", metavar="NAME")
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_set_host)
    q = ssub.add_parser("rename")
    q.add_argument("old", metavar="OLD")
    q.add_argument("new", metavar="NEW")
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_rename)
    q = ssub.add_parser("doctor")
    q.add_argument("rest", nargs=argparse.REMAINDER)
    q.set_defaults(func=cmd_old_doctor)
    for verb, func in (("get", cmd_get), ("set-oauth", cmd_set_oauth)):
        q = ssub.add_parser(verb)
        q.add_argument("rest", nargs=argparse.REMAINDER)
        q.set_defaults(func=func)
