"""The `nexgen nightly` verbs: turn the optional night pass on or off, look at it, run it by hand.

One job: parse the four small verbs and print one short answer. The pass itself lives in
`nexgen_core.nightly`; the timer lives in `nexgen_core.nightly_schedule`.
"""
from __future__ import annotations

from nexgen_core import nightly, nightly_schedule
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_engine_root, resolve_home, resolve_vault_data

CHOICES = ("cli", "orca", "dream")


def _paths():
    home = resolve_home()
    return home, resolve_engine_root(home), resolve_vault_data(home)


def cmd_on(args) -> int:
    home, engine_root, vault = _paths()
    if args.dry_run:
        message = t("Would install a nightly timer at 04:00 local time.")
        if args.json:
            return machine_out.finish(0, {"changed": False, "enabled": False, "message": message})
        print(message)
        return 0
    ok, message = nightly_schedule.enable(home=home, engine_root=engine_root, vault_data=vault, vault=vault,
                                          log=lambda _line: None)
    if ok:
        nightly.set_enabled(True, home=home)
    if args.json:
        return machine_out.finish(0 if ok else 1, {"changed": ok, "enabled": ok, "message": message},
                                  error=message, remedy=t("Run 'nexgen init', then 'nexgen nightly on' again."))
    print(message)
    return 0 if ok else 1


def cmd_off(args) -> int:
    home, _engine_root, _vault = _paths()
    if args.dry_run:
        message = t("Would remove the nightly timer and keep the record of past runs.")
        if args.json:
            return machine_out.finish(0, {"changed": False, "enabled": True, "message": message})
        print(message)
        return 0
    ok, message = nightly_schedule.disable(home=home, log=lambda _line: None)
    if ok:
        nightly.set_enabled(False, home=home)
    if args.json:
        return machine_out.finish(0 if ok else 1, {"changed": ok, "enabled": False, "message": message},
                                  error=message, remedy=t("Run this command on the computer that owns the timer."))
    print(message)
    return 0 if ok else 1


def cmd_status(args) -> int:
    home, _engine_root, _vault = _paths()
    found = nightly.status(home=home)
    found["armed"] = nightly_schedule.armed(home)
    if args.json:
        machine_out.emit({"ok": True, **found})
        return 0
    print(t("Night pass: {state}", state=t("on") if found["enabled"] else t("off")))
    if found.get("armed") is not None:
        print(t("Scheduler: {state}", state=t("armed") if found["armed"] else t("not armed")))
    last = found.get("last") or {}
    if not last:
        print(t("Last run: none yet."))
        return 0
    print(t("Last run: {at}, {result}", at=last.get("at", "?"), result=last.get("result", "?")))
    for name in nightly.ORDER:
        step = (last.get("steps") or {}).get(name)
        if not step:
            continue
        detail = step.get("status") or step.get("result") or "?"
        if step.get("before") or step.get("after"):
            detail += f" ({step.get('before')} -> {step.get('after')})"
        if step.get("why"):
            detail += f": {step['why']}"
        print(f"  {name}: {detail}")
    return 0


def _cli_lines(step: dict) -> list[str]:
    lines = []
    for name, item in (step.get("items") or {}).items():
        line = f"  {name}: {item.get('status', '?')}"
        offered = item.get("latest") if item.get("status") in ("would_update", "in_use") else None
        after = offered or item.get("after")
        if item.get("before") and after and item["before"] != after:
            line += f" ({item['before']} -> {after})"
        if item.get("why"):
            line += f": {item['why']}"
        lines.append(line)
    return lines


def cmd_run(args) -> int:
    home, _engine_root, vault = _paths()
    result = nightly.run(check=bool(args.check), only=tuple(args.only or ()), home=home, vault=vault)
    if args.json:
        machine_out.emit({"ok": result["result"] == "ok", **result})
        return 0
    print(t("Night pass {at}: {result}", at=result["at"], result=result["result"]))
    steps = result.get("steps") or {}
    if "cli" in steps:
        print(t("Agent CLIs:"))
        lines = _cli_lines(steps["cli"])
        print("\n".join(lines) if lines else "  " + t("none installed"))
    if "orca" in steps:
        step = steps["orca"]
        line = t("Orca server: {status}", status=step.get("status", "?"))
        if step.get("before") or step.get("after"):
            line += f" ({step.get('before')} -> {step.get('after')})"
        if step.get("why"):
            line += f": {step['why']}"
        print(line)
    if "dream" in steps:
        step = steps["dream"]
        line = t("Dreaming: {status}", status=step.get("status", "?"))
        if step.get("proposal"):
            line += f" ({step['proposal']})"
        if step.get("why"):
            line += f": {step['why']}"
        print(line)
    return 0


def register(sub) -> None:
    p = sub.add_parser("nightly", help=t("The optional night pass: agent CLIs, the Orca server, a Dreaming proposal"))
    nsub = p.add_subparsers(dest="nightly_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])

    for verb, function, help_text in (
        ("on", cmd_on, t("Turn the night pass on at 04:00 local time")),
        ("off", cmd_off, t("Turn the night pass off and remove its timer")),
    ):
        q = nsub.add_parser(verb, help=help_text)
        machine_out.add_write_options(q)
        q.set_defaults(func=function)

    q = nsub.add_parser("status", help=t("Say whether the night pass is on and how its last run went"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.set_defaults(func=cmd_status)

    q = nsub.add_parser("run", help=t("Run the night pass now (the timer calls this)"))
    q.add_argument("--check", "--dry-run", dest="check", action="store_true",
                   help=t("Look only: say what would move, change nothing"))
    q.add_argument("--only", action="append", choices=CHOICES,
                   help=t("Only this duty (repeatable): cli, orca, dream"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.set_defaults(func=cmd_run)
