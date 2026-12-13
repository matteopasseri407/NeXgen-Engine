"""The `nexgen nightly run` command for running the optional night pass on demand.

One job: parse the run options and print one short answer. The pass itself lives in
`nexgen_core.nightly`.
"""
from __future__ import annotations

from nexgen_core import nightly
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home, resolve_vault_data

CHOICES = ("cli", "orca", "dream")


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
    home = resolve_home()
    vault = resolve_vault_data(home)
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
    p = sub.add_parser("nightly", help=t("Run the optional night pass"))
    nsub = p.add_subparsers(dest="nightly_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])

    q = nsub.add_parser("run", help=t("Run the night pass now"))
    q.add_argument("--check", "--dry-run", dest="check", action="store_true",
                   help=t("Look only: say what would move, change nothing"))
    q.add_argument("--only", action="append", choices=CHOICES,
                   help=t("Only this duty (repeatable): cli, orca, dream"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.set_defaults(func=cmd_run)
