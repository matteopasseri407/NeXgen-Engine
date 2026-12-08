# nexgen: one-job reason="print the checklist that prepares Orca for this machine, for a bot to read and run step by step"
"""The verb `nexgen orca plan`: Orca's base setup at a glance.

One job: print the steps `orca_plan` builds, as JSON for a bot or as short lines
for a person. It never writes: the bot that reads the list asks before it runs
each step, and the steps that need the person say so.
"""
from __future__ import annotations

import json

from nexgen_core import orca_panel, orca_plan, team_plan
from nexgen_core.cli.team_cmds import orca_json
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_engine_root, resolve_vault_data
from nexgen_core.team_roles import TeamError, load_team, team_dir


def cmd_orca_plan(args) -> int:
    """Each step with its state, its command and who runs it."""
    from nexgen_core.cli import machine_out

    engine_root = resolve_engine_root()
    try:
        team = load_team(team_dir(engine_root))
    except TeamError as exc:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(
                "; ".join(exc.problems) or t("The role files are not valid."),
                t("Run 'nexgen doctor' to check the engine files, then retry."),
                problems=exc.problems,
            ))
            return 2
        print(t("The role files are not valid:"))
        for problem in exc.problems:
            print(f"  - {problem}")
        return 2
    core = [r for r in team if r.pack == "core"]
    state = team_plan.read_orca()
    steps = orca_plan.build_steps(core, state, resolve_vault_data(),
                                  plugin_dir=engine_root.parent / orca_panel.PLUGIN_DIRNAME,
                                  local_template=next((r for r in team if r.id == "local"), None))
    if args.json:
        print(json.dumps({"orca": orca_json(state), "steps": steps}, indent=2, ensure_ascii=False))
        return 0
    for step in steps:
        print(f"[{step['status']}] {step['id']} ({step['who']}): {step['command']}")
        if step["note"]:
            print(f"    {step['note']}")
    return 0


def register(sub) -> None:
    p = sub.add_parser("orca", help=t("Preparing Orca for this machine"))
    osub = p.add_subparsers(dest="orca_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])
    from nexgen_core.cli import orca_clean_cmds
    orca_clean_cmds.register(osub)

    q = osub.add_parser("plan", help=t("List the steps that prepare Orca here, with their state and who runs each"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_plan)
