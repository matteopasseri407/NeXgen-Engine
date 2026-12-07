"""`nexgen import`: stubs from a live CLI config, for a person or as one JSON object."""
from __future__ import annotations

import sys

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def _refuse(args, code: int, error: str, remedy: str) -> int:
    if getattr(args, "json", False):
        machine_out.emit(machine_out.failure(error, remedy, dry_run=not getattr(args, "apply", False)))
    else:
        print(error, file=sys.stderr)
    return code


def cmd_import(args) -> int:
    from nexgen_core import renderer_cli

    apply = getattr(args, "apply", False)
    if apply and getattr(args, "dry_run", False):
        # Mutually exclusive by hand: the error must name the two flags and
        # why, and this is where the combination is decided.
        return _refuse(args, 2, t("STOP: --dry-run and --apply contradict each other; pick one."),
                       t("Run it with --dry-run to look, or with --apply to write."))
    target = "claude" if args.source == "claudecode" else args.source
    if getattr(args, "json", False):
        return _import_json(args, renderer_cli, target, apply)
    argv = ["--adopt", target]
    if apply:
        argv.append("--apply")
    return renderer_cli.main(argv)


def _import_json(args, u, target: str, apply: bool) -> int:
    from nexgen_core import adopt_plan

    remedy = t("Fix what the message says, then run the same command again.")
    found: list = []
    try:
        _code, _out, err = machine_out.run_quietly(lambda: found.append(adopt_plan.build(u, target)) or 0)
    except SystemExit as stop:  # an unreadable live config stops the reader itself
        return _refuse(args, int(stop.code or 1), t("The live config of {cli} cannot be read.", cli=target), remedy)
    plan = found[0]
    if plan.code:
        return _refuse(args, plan.code, plan.error or plan.note or machine_out.first_line(err), remedy)
    payload = {"ok": True, "changed": False, "dry_run": not apply, "source": target,
               "servers": plan.names, "stubs": "\n".join(plan.stubs)}
    if apply and plan.names:
        ok, message, backup = adopt_plan.apply(u, plan)
        if not ok:
            return _refuse(args, 2, message, remedy)
        payload.update(changed=True, backup=backup.name)
    machine_out.emit(payload)
    return 0
