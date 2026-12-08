"""The verb `nexgen secret status`: which keys are missing, by name (`set`, `remove` and `list` are in `secret_write_cmds`).

One job: print the answer of `secret_status` as short lines or as one JSON object. It never prints a value,
never a length of one: a bot relays this to a person, who types the value at the keyboard of the machine.
"""
from __future__ import annotations

from nexgen_core.cli import machine_out, secret_legacy_cmds, secret_write_cmds
from nexgen_core.i18n import t


def cmd_secret_status(args) -> int:
    """List the missing keys and, for each, the servers that use it and the command that adds it."""
    from nexgen_core import secret_status

    try:
        result = secret_status.status()
    except (secret_status.SecretStatusError, OSError, ValueError, TypeError) as exc:
        remedy = t("Run 'nexgen doctor' to see what is wrong with the MCP manifest, then ask again.")
        error = t("The MCP manifest could not be read, so what is missing cannot be said ({error}).", error=exc)
        if args.json:
            machine_out.emit(machine_out.failure(error, remedy))
        else:
            print(error)
            print(remedy)
        return 2
    how = t("At this machine's keyboard, run: nexgen secret set <NAME>")
    if args.json:
        machine_out.emit({"ok": True, "changed": False, **result, "how_to_add": how})
        return 0
    if not result["missing"]:
        print(t("No key is missing ({count} present).", count=result["present"]))
        return 0
    _print_missing(result["missing"])
    return 0


def _print_missing(missing: list[dict]) -> None:
    """Secrets first, then the configuration variables, each with the command that really provides it."""
    for kind, title in (("secret", t("{count} key(s) missing:", count=_count(missing, "secret"))),
                        ("config", t("{count} configuration variable(s) missing (not secrets):",
                                     count=_count(missing, "config")))):
        items = [item for item in missing if item["kind"] == kind]
        if items:
            print(title)
        for item in items:
            print("  " + t("{name}: used by {servers}", name=item["name"], servers=", ".join(item["used_by"])))
            print("    " + _how(item))


def _count(missing: list[dict], kind: str) -> int:
    return sum(item["kind"] == kind for item in missing)


def _how(item: dict) -> str:
    command = item["command"]
    if command is None:
        return t("The engine has no command that sets it: add it to this computer's user environment, "
                 "then run 'nexgen sync'.")
    if command.startswith("nexgen stack up"):
        return t("If that service runs on this computer: {command}", command=command)
    return t("At this machine's keyboard, run: {command}", command=command)


def register(sub) -> None:
    p = sub.add_parser("secret", help=t("The keys the connectors need: see what is missing, store or remove one"))
    ssub = p.add_subparsers(dest="secret_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])
    q = ssub.add_parser("status", help=t("Say which keys are missing and who uses each (never a value)"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_secret_status)
    secret_write_cmds.register(ssub)
    secret_legacy_cmds.register(ssub)
