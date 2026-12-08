"""The verb `nexgen orca quota`: the check with no model that stands in front of an automation.

One job: turn `orca_quota`'s answer into an exit code a precheck reads. 0 starts the run, 1 skips it.
When the quota is unknown the main automation starts and its reserve twin does not. A name Orca does not list
exits 2, with or without `--missing`, so a typo starts nothing.
"""
from __future__ import annotations

import sys

from nexgen_core import orca_quota
from nexgen_core.checks.orca_checks import _binary
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def cmd_orca_quota(args) -> int:
    try:
        used = orca_quota.windows(_binary(), args.provider)
    except orca_quota.UnknownProvider as mistake:
        print(t("Unknown provider '{provider}': use one of {names}.", provider=args.provider,
                names=", ".join(mistake.valid)), file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": False, "changed": False, "provider": args.provider, "valid": mistake.valid})
        return 2
    room = True if used is None else orca_quota.has_room(used, args.below)
    code = 0 if room != args.missing else 1
    if used is None:
        print(t("Quota of {provider} unknown: the main automation runs, not the reserve.", provider=args.provider),
              file=sys.stderr)
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "provider": args.provider, "known": used is not None,
                          "has_quota": room, "below": args.below, "windows": used or {}})
    elif used is not None:
        numbers = ", ".join(f"{window} {percent:g}%" for window, percent in used.items())
        said = t("{provider} has quota ({numbers}).", provider=args.provider, numbers=numbers) if room \
            else t("{provider} is out of quota ({numbers}).", provider=args.provider, numbers=numbers)
        print(said)
    return code


def register(orca_verbs) -> None:
    q = orca_verbs.add_parser("quota", help=t("Exit 0 while a provider has quota, 2 for an unknown name; for an automation"))
    q.add_argument("provider", help=t("Whose plan to read, such as claude, codex or opencode-go"))
    q.add_argument("--below", type=float, default=orca_quota.BELOW,
                   help=t("Out of quota when any window reaches this percent (default: 95)"))
    q.add_argument("--missing", action="store_true",
                   help=t("The opposite: exit 0 only when the provider is out of quota"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_quota)
