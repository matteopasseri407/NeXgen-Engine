# nexgen: one-job reason="the two verbs on this computer's Orca: list what is left or differs, and offer the missing bots"
"""The verbs `nexgen orca plan` and `nexgen orca apply`.

One job: print the steps `orca_plan` builds and the differences from `orca.yaml` `orca_align` finds, and on
`apply` hand the missing bots to Orca as offer cards. `plan` never writes. `apply` runs no plugin command and
removes nothing; what is left it prints as exact commands.
"""
from __future__ import annotations

import json

from nexgen_core import orca_align, orca_panel, orca_plan, team_plan
from nexgen_core.cli.team_cmds import _hand_to_orca, orca_json
from nexgen_core.config import ConfigError
from nexgen_core.i18n import t
from nexgen_core.modules import team_pack_paths
from nexgen_core.paths import resolve_engine_root, resolve_vault_data
from nexgen_core.team_roles import TeamError, load_common, load_team, team_dir

def _alignment():
    """(the alignment or None without `orca.yaml`, the error text of a file that cannot be used)."""
    try:
        return orca_align.alignment(resolve_vault_data()), ""
    except ConfigError as exc:
        return None, str(exc)


def _describe(item: dict) -> str:
    line = f"[{item['state']}] {item['kind']} {item['id']} ({item['who']})"
    line += f": {item['command']}" if item["command"] else ""
    return line + (f"\n    {item['note']}" if item["note"] else "")


def _print_alignment(found, error: str) -> None:
    """The part of the plan that comes from `orca.yaml`, as short lines."""
    if error:
        print(t("orca.yaml cannot be used: {error}", error=error))
    elif found is None:
        print(_missing_alignment_message())
    elif found.orca != "ok":
        print(t("Orca is not installed here, so orca.yaml has nothing to align.") if found.orca == "absent"
              else t("Orca did not answer, so its alignment with orca.yaml is unknown."))
    elif not found.differences:
        print(t("Orca's plugins and bots here match orca.yaml."))
    else:
        for difference in found.differences:
            print(_describe(difference.to_dict()))


def _missing_alignment_message() -> str:
    """The one-line remedy when this Vault has no shared Orca inventory."""
    return t("The Vault has no orca.yaml, so plugins and bots are not compared. Create it by copying "
             "03-INFRA/agent-universal-layer/mcp/orca.yaml.example to orca.yaml beside manifest.yaml.")


def cmd_orca_plan(args) -> int:
    """Each step with its state, its command and who runs it."""
    from nexgen_core.cli import machine_out

    engine_root = resolve_engine_root()
    vault_data = resolve_vault_data()
    warnings: list[str] = []
    try:
        team = load_team(team_dir(engine_root), team_pack_paths(vault_data), warnings=warnings)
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
    if warnings and not getattr(args, "json", False):
        for warning in warnings:
            print(t("Warning: {message}", message=warning))
    core = [r for r in team if r.pack == "core"]
    state = team_plan.read_orca(include_panel=True)
    steps = orca_plan.build_steps(core, state, resolve_vault_data(),
                                  plugin_dir=engine_root.parent / orca_panel.PLUGIN_DIRNAME,
                                  local_template=next((r for r in team if r.id == "local"), None),
                                  shared_rules=load_common(team_dir(engine_root)))
    found, error = _alignment()  # a wrong orca.yaml is said here, and never takes the checklist away
    if args.json:
        payload = {"orca": orca_json(state), "steps": steps}
        if found is not None:
            payload["alignment"] = found.to_dict()
        else:
            payload["alignment"] = {"status": "missing", "message": _missing_alignment_message()}
        if error:
            payload["alignment"] = {"error": error}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    for step in steps:
        line = f"[{step['status']}] {step['id']}"
        if step["command"]:
            line += f" ({step['who']}): {step['command']}"
        print(line)
        if step["note"]:
            print(f"    {step['note']}")
    _print_alignment(found, error)
    return 0


def _apply(found, dry_run: bool) -> list[dict]:
    """One result per difference: `offered`, `would-run`, `refused`, `failed` or `left`."""
    results, offers_refused = [], False
    for difference in found.differences:
        item = {**difference.to_dict(), "status": "left", "message": ""}
        results.append(item)
        if difference.who != "bot" or offers_refused:
            continue
        if dry_run:
            item["status"] = "would-run"
            continue
        item["status"], said = _hand_to_orca(list(difference.argv), found.binary)
        if item["status"] == "offered":
            item["message"] = t("The card is in the chat: the person presses Create.")
        elif item["status"] == "refused":
            offers_refused = True
            item["message"] = t("Orca refused: an offer can only be made from a bot's chat. It has to be run from a bot, in chat.")
        else:
            item["message"] = " ".join(said.split())[:200]
    return results


def cmd_orca_apply(args) -> int:
    """Offer the missing bots; print the exact command for the rest."""
    from nexgen_core.cli import machine_out

    found, error = _alignment()
    if error:
        remedy = t("Fix the line named above, then run 'nexgen orca plan'.")
        if args.json:
            machine_out.emit(machine_out.failure(error, remedy))
        else:
            print(t("orca.yaml cannot be used: {error}", error=error))
            print(remedy)
        return 2
    if found is None or found.orca != "ok":
        # No file, or no Orca: nothing to do is not a failure. An Orca that does not answer is one.
        silent = found is not None and found.orca == "silent"
        message = (t("Orca did not answer, so its alignment with orca.yaml is unknown.") if silent
                   else t("Orca is not installed here, so orca.yaml has nothing to align.") if found
                   else t("This Vault has no orca.yaml, so there is nothing to align."))
        if args.json:
            return machine_out.finish(1 if silent else 0, {"changed": False, "results": [], "message": message},
                                      remedy=t("Start Orca once, then run 'nexgen doctor' again."))
        print(message)
        return 1 if silent else 0
    results = _apply(found, args.dry_run)
    code = 1 if any(r["status"] == "failed" for r in results) else 0
    changed = any(r["status"] == "offered" for r in results)
    if args.json:
        return machine_out.finish(code, {"changed": changed, "dry_run": args.dry_run, "results": results},
                                  error=t("Orca could not take every offer."),
                                  remedy=t("Read the message of each failed entry, then run 'nexgen orca apply' again."))
    if not results:
        print(t("Orca's plugins and bots here match orca.yaml."))
    for result in results:
        print(f"{result['status']}: {_describe(result)}")
        if result["message"]:
            print(f"    {result['message']}")
    return code


def register(sub) -> None:
    from nexgen_core.cli import machine_out

    p = sub.add_parser("orca", help=t("Preparing Orca for this machine"))
    osub = p.add_subparsers(dest="orca_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])
    from nexgen_core.cli import orca_clean_cmds, orca_quota_cmds
    orca_clean_cmds.register(osub)
    orca_quota_cmds.register(osub)

    q = osub.add_parser("plan", help=t("List the steps that prepare Orca here, with their state and who runs each"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_plan)

    q = osub.add_parser("apply", help=t("Offer the bots orca.yaml wants here and print the commands that stay with a person"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_orca_apply)
