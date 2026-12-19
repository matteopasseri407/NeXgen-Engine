# nexgen: one-job reason="show the team the role files describe against this machine and Orca, and propose its bots on request"
"""The verbs on the neutral bot team: `nexgen team plan` and `nexgen team offer` (`adopt` is registered here too).

One job: say what the team would be here, and hand Orca the cards that propose
it. `plan` only reads. `offer` prints the exact `orca bot create --offer`
command for each bot Orca does not have yet, and with `--run` hands them to
Orca, which creates a bot only when the person presses Create. Orca accepts an
offer from a bot's chat only, so a refusal is reported as that, in one line.
"""
from __future__ import annotations

import json
import shlex
import socket
import subprocess

from nexgen_core import team_plan
from nexgen_core.cli import team_adopt_cmds
from nexgen_core.i18n import t
from nexgen_core.modules import team_pack_paths
from nexgen_core.paths import resolve_engine_root, resolve_vault_data
from nexgen_core.processes import no_window_kwargs
from nexgen_core.team_roles import TeamError, load_team, team_dir

RUN_TIMEOUT_SECONDS = 60  #: Orca waits for nothing here; slower than this is a hang


def _load(args):
    """The selected roles and what Orca says, or an exit code after printing why not."""
    from nexgen_core.cli import machine_out

    vault_data = resolve_vault_data()
    warnings: list[str] = []
    try:
        core_dir = team_dir(resolve_engine_root())
        core_roles = load_team(core_dir)
        all_roles = load_team(core_dir, team_pack_paths(vault_data), warnings=warnings)
        builtin_packs = {r.pack for r in core_roles}
        extra_packs = list(dict.fromkeys(r.pack for r in all_roles if r.pack not in builtin_packs))
        packs = list(dict.fromkeys([*(args.pack or []), *extra_packs]))
        selected = team_plan.select_roles(all_roles, packs, getattr(args, "role", None))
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
    except ValueError as exc:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(str(exc), t("Check the pack or role name and run the command again.")))
            return 2
        print(str(exc))
        return 2
    if warnings and not getattr(args, "json", False):
        for warning in warnings:
            print(t("Warning: {message}", message=warning))
    return selected, team_plan.read_orca(), warnings


def orca_json(state: team_plan.OrcaState) -> dict:
    return {"present": state.binary is not None, **({"version": state.version} if state.binary else {})}


def _describe(entry: dict) -> str:
    exists = {True: t("already on Orca"), False: t("not on Orca yet"), None: t("Orca did not say")}[entry["exists"]]
    where = {"here": t("belongs on this machine"), "elsewhere": t("belongs on the server"),
             "unknown": t("belongs on the server, and this machine has not recorded its role")}[entry["placement"]]
    if entry["adopted"]:
        exists = t("covered by the adopted bot {bot}", bot=entry["adopted"]["name"])
    return t("{name}: {exists}, {where} ({pack}, {tier})", name=entry["name"], exists=exists, where=where,
             pack=entry["pack"], tier=entry["tier"])


def cmd_team_plan(args) -> int:
    """Per role: where it goes, whether Orca has it, what this machine lacks."""
    loaded = _load(args)
    if isinstance(loaded, int):
        return loaded
    selected, state, warnings = loaded
    entries = team_plan.build_plan(selected, state, resolve_vault_data())
    if args.json:
        payload = {"orca": orca_json(state), "roles": entries}
        if warnings:
            payload["warnings"] = warnings
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    if state.binary is None:
        print(t("Orca is not installed on this machine, so the bots cannot be checked."))
    elif state.bots is None:
        print(t("Orca did not answer 'orca bot list', so the bots cannot be checked."))
    for entry in entries:
        print(_describe(entry))
        for kind, label in (("skills", t("skills")), ("mcp", t("MCP servers")), ("spaces", t("Vault spaces"))):
            if entry["missing"][kind]:
                print("  " + t("missing {kind}: {names}", kind=label, names=", ".join(entry["missing"][kind])))
    return 0


def _refused_outside_a_bot(text: str) -> bool:
    return "bot's chat" in text.lower() or "bot’s chat" in text.lower()


def _hand_to_orca(command: list[str], binary: str) -> tuple[str, str]:
    """Run one offer. Returns `offered`, `refused` or `failed`, and what Orca said."""
    try:
        done = subprocess.run([binary, *command[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=RUN_TIMEOUT_SECONDS, stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        return "failed", str(exc)
    said = f"{done.stdout} {done.stderr}"
    try:
        reply = json.loads(done.stdout or "")
        said = str((reply.get("error") or {}).get("message") or said) if isinstance(reply, dict) else said
    except ValueError:  # nexgen: allow reason="a reply that is not JSON is judged by its exit code and text"
        pass
    if done.returncode == 0:
        return "offered", said
    return ("refused" if _refused_outside_a_bot(said) else "failed"), said


def _status(entry: dict, explicit: bool) -> str:
    if entry["exists"]:
        return "exists"
    if len(entry.get("candidates") or []) > 1:
        return "choose"
    if entry.get("candidate"):
        return "adopt"
    if not explicit and entry["placement"] != "here":
        return entry["placement"]
    return "proposed"


def _offer_entry(entry: dict, roles: dict, host: str, explicit: bool) -> dict:
    status = _status(entry, explicit)
    if status == "adopt":
        bot = entry["candidate"]
        command = ["nexgen", "team", "adopt", "--bot", str(bot.get("name") or bot["id"]), "--role", entry["id"]]
    elif status == "choose":
        command = []
    else:
        command = team_plan.offer_command(roles[entry["id"]], host)
    result = {"role": entry["id"], "status": status, "command": command}
    if status == "choose":
        result["candidates"] = [str(bot.get("name") or bot.get("id")) for bot in entry["candidates"]]
    return result


def cmd_team_offer(args) -> int:
    """Propose each missing bot as a card: print the command, or with --run hand it to Orca."""
    loaded = _load(args)
    if isinstance(loaded, int):
        return loaded
    selected, state, warnings = loaded
    if state.binary is None:
        print(t("Orca is not installed on this machine, so there is nothing to propose to."))
        return 0
    if state.bots is None:
        print(t("Orca did not answer 'orca bot list', so what exists is unknown and nothing is proposed."))
        return 1
    host = socket.gethostname()
    by_id = {r.id: r for r in selected}
    entries = team_plan.build_plan(selected, state, resolve_vault_data(), host)
    offers = [_offer_entry(entry, by_id, host, bool(args.role)) for entry in entries]
    code = 0
    for offer in offers:
        if offer["status"] != "proposed" or not args.run:
            continue
        offer["status"], said = _hand_to_orca(offer["command"], state.binary)
        if offer["status"] != "offered":
            code = 1
        if offer["status"] == "refused":
            offer["message"] = t("Orca refused: an offer can only be made from a bot's chat. It has to be run from a bot, in chat.")
        elif offer["status"] == "failed":
            offer["message"] = t("Orca could not offer {role}: {reason}", role=offer["role"], reason=" ".join(said.split())[:200])
        if "message" in offer and not args.json:
            print(offer["message"])
        if offer["status"] == "refused":
            break
    if args.json:
        print(json.dumps({"orca": orca_json(state), "offers": offers}, indent=2, ensure_ascii=False))
        return code
    todo = [o for o in offers if o["status"] == "proposed"]
    if not any(o["status"] in ("proposed", "offered", "refused", "failed", "adopt", "choose") for o in offers):
        print(t("Nothing to offer: every role of the team that belongs here is already on Orca."))
    if todo and any(o["status"] in ("refused", "failed") for o in offers):
        print(t("Not offered: Orca stopped at the first refusal. Run these from a bot's chat:"))
    for offer in todo:
        print(shlex.join(offer["command"]))
    for offer in offers:
        if offer["status"] == "adopt":
            print(t("Existing {role} bot; adopt it instead of creating another: {command}",
                    role=offer["role"], command=shlex.join(offer["command"])))
        elif offer["status"] == "choose":
            print(t("Several existing bots may match {role}: {names}. Choose one to adopt before offering a new bot.",
                    role=offer["role"], names=", ".join(offer["candidates"])))
    for offer in offers:
        if offer["status"] == "offered":
            print(t("Offered {role}: the person presses Create to accept.", role=offer["role"]))
    return code


def register(sub) -> None:
    p = sub.add_parser("team", help=t("The team of bots: what it would be here and the cards that propose it"))
    tsub = p.add_subparsers(dest="team_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])

    q = tsub.add_parser("plan", help=t("Show each role, where it goes, whether Orca has it and what is missing here"))
    q.add_argument("--pack", action="append", help=t("Add an optional pack (repeatable)"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_team_plan)

    q = tsub.add_parser("offer", help=t("Propose the bots Orca does not have yet, as cards the person accepts"))
    q.add_argument("--pack", action="append", help=t("Add an optional pack (repeatable)"))
    q.add_argument("--role", action="append", help=t("Propose only this role, wherever it belongs (repeatable)"))
    q.add_argument("--run", action="store_true", help=t("Hand the offers to Orca instead of only printing them"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_team_offer)

    team_adopt_cmds.register(tsub)
