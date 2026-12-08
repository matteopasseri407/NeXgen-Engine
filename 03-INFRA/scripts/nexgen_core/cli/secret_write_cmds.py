"""The verbs `nexgen secret set | remove | list`: the person's side of the credential store.

One job: turn the store's operations into short lines or one JSON object. `set` asks for the value at the keyboard
of this machine, hidden, and refuses without one: a value never comes from an argument, from the environment (both
show in the process list) or from a pipe a bot could feed. No answer here ever holds a value.
"""
from __future__ import annotations

import sys

from nexgen_core import keyboard
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.secrets_store import layout as store_layout
from nexgen_core.secrets_store import operations, publish
from nexgen_core.secrets_store.age_cli import SecretsError


def _fail(args, error: str, remedy: str, code: int = 2) -> int:
    if args.json:
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error)
        if remedy:
            print(remedy)
    return code


def _read_value(name: str) -> str | None:
    """The value, typed hidden at the keyboard; None when nothing was typed."""
    try:
        return keyboard.ask_hidden(t("Value for {name} (hidden, Enter to confirm): ", name=name)) or None
    except (EOFError, KeyboardInterrupt):  # nexgen: allow reason="Ctrl-C or end of input at the prompt stores nothing"
        return None


def cmd_secret_set(args) -> int:
    where = "this_host" if args.this_host else "shared"
    if args.dry_run:
        payload = {"ok": True, "changed": False, "dry_run": True, "name": args.name, "scope": where}
        if args.json:
            machine_out.emit(payload)
        else:
            print(t("Would store {name} ({scope}), asking for the value at the keyboard.", name=args.name, scope=where))
        return 0
    if not keyboard.present():
        return _fail(args, t("The value is typed at the keyboard of this machine: no keyboard here, nothing was stored."),
                     t("At this machine's keyboard, run: nexgen secret set {name}", name=args.name), 3)
    value = _read_value(args.name)
    if value is None:
        return _fail(args, t("No value was typed, nothing was stored."), t("Run it again and type the value."))
    try:
        result = operations.set_value(store_layout.current(), args.name, value, this_host=args.this_host)
    except SecretsError as exc:
        return _fail(args, str(exc), exc.remedy)
    for warning in result["warnings"]:
        print(f"[secrets] [warn] {warning}", file=sys.stderr)
    published, why = publish.publish(store_layout.current())
    if args.json:
        machine_out.emit({"ok": True, "changed": True, **{k: v for k, v in result.items() if k != "warnings"},
                          "published": published, **({"publish_error": why} if why else {})})
    else:
        print(t("{name} stored ({scope}); {count} key(s) ready for this machine's tools.",
                name=result["name"], scope=where, count=result["exported"]))
        if why:
            print(why)
    return 0


def cmd_secret_remove(args) -> int:
    layout = store_layout.current()
    try:
        if args.dry_run:
            held = operations.list_names(layout)
            if args.name not in held["shared"] + held["this_host"]:
                raise SecretsError(t("'{name}' is not stored.", name=args.name), t("Run 'nexgen secret list' to see the names."))
            result = {"name": args.name, "revoked": args.revoked}
        else:
            result = operations.remove_value(layout, args.name, revoked=args.revoked)
    except SecretsError as exc:
        return _fail(args, str(exc), exc.remedy)
    published, why = (False, "") if args.dry_run else publish.publish(layout)
    if args.json:
        machine_out.emit({"ok": True, "changed": not args.dry_run, "dry_run": args.dry_run, **result,
                          "published": published, **({"publish_error": why} if why else {})})
    elif args.dry_run:
        print(t("Would remove {name}.", name=args.name))
    else:
        print(t("{name} removed.", name=args.name))
        if why:
            print(why)
    return 0


def cmd_secret_list(args) -> int:
    try:
        held = operations.list_names(store_layout.current())
    except SecretsError as exc:
        return _fail(args, str(exc), exc.remedy)
    if args.json:
        machine_out.emit({"ok": True, "changed": False, **held})
        return 0
    print(t("{count} shared key(s):", count=len(held["shared"])))
    for name in held["shared"]:
        print(f"  {name}")
    print(t("{count} key(s) for this machine only:", count=len(held["this_host"])))
    for name in held["this_host"]:
        print(f"  {name}")
    return 0


def register(ssub) -> None:
    """Add the three verbs under `nexgen secret`."""
    q = ssub.add_parser("set", help=t("Store a key: the value is typed hidden at this machine's keyboard"))
    q.add_argument("name", metavar="NAME")
    q.add_argument("--this-host", action="store_true", help=t("Keep it for this machine only, not for the others"))
    q.add_argument("--dry-run", action="store_true", help=t("Say what would happen, change nothing"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_secret_set)
    q = ssub.add_parser("remove", help=t("Remove a key from the store"))
    q.add_argument("name", metavar="NAME")
    q.add_argument("--revoked", action="store_true", help=t("The key is dead: its value can never be stored again"))
    q.add_argument("--dry-run", action="store_true", help=t("Say what would happen, change nothing"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_secret_remove)
    q = ssub.add_parser("list", help=t("List the stored keys by name (never a value)"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_secret_list)
