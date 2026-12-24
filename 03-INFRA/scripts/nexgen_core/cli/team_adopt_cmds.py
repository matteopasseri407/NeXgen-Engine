"""The verb `nexgen team adopt`: say that a bot Orca already has covers a role here.

nexgen: one-job reason="parse the options of `team adopt`, check the bot and the role, and record, list or remove an adoption"
One job: the command line over `team_adopted`. It checks the bot against
`orca bot list --json` and the role against the shipped role files, writes only
this machine's state, and never touches the bot.
"""
from __future__ import annotations

from nexgen_core import team_adopted, team_plan
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.modules import team_pack_paths
from nexgen_core.paths import resolve_engine_root, resolve_vault_data
from nexgen_core.team_roles import load_team, team_dir


def _fail(args, error: str, remedy: str, code: int = 2) -> int:
    """The one shape of a refusal: what is wrong and what to type next."""
    if args.json:
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error)
        print(remedy)
    return code


def _list(args) -> int:
    """Every adoption, with whether Orca still has that bot (None when Orca cannot say)."""
    adopted = team_adopted.load()
    bots = team_plan.read_orca().bots if adopted else None
    rows = []
    for role, entry in sorted(adopted.items()):
        live = team_adopted.covering(entry, bots)
        rows.append({"role": role, **(live or entry), "on_orca": None if bots is None else live is not None})
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "adopted": rows})
        return 0
    if not rows:
        print(t("No bot is adopted on this machine."))
    for row in rows:
        state = {True: t("already on Orca"), False: t("not on Orca any more"), None: t("Orca did not say")}[row["on_orca"]]
        print(t("{role}: {bot} ({id}), {state}", role=row["role"], bot=row["name"], id=row["id"], state=state))
    return 0


def _settle(args, adopted: dict, after: dict, done: str, would: str) -> int:
    """Write the new record unless it is a dry run or nothing differs, and say which happened."""
    changed = after != adopted
    if changed and not args.dry_run:
        team_adopted.save(after)
    message = t("Nothing to change.") if not changed else would if args.dry_run else done
    if args.json:
        machine_out.emit({"ok": True, "changed": changed and not args.dry_run, "dry_run": args.dry_run,
                          "role": args.role, "bot": after.get(args.role), "message": message})
    else:
        print(message)
    return 0


def _remove(args) -> int:
    """Forget the adoption of one role; the bot stays as it is."""
    if not args.role:
        return _fail(args, t("Say which role to forget."), "nexgen team adopt --remove --role <role>")
    adopted = team_adopted.load()
    after = {role: bot for role, bot in adopted.items() if role != args.role}
    return _settle(args, adopted, after, t("Forgot the adopted bot of {role}.", role=args.role),
                   t("Would forget the adopted bot of {role}.", role=args.role))


def _adopt(args) -> int:
    """Check the role and the bot, then record that this bot covers it."""
    if not args.bot or not args.role:
        return _fail(args, t("Say which bot covers which role."), "nexgen team adopt --bot <name or id> --role <role>")
    vault_data = resolve_vault_data()
    warnings: list[str] = []
    try:
        known = [r.id for r in load_team(team_dir(resolve_engine_root()), team_pack_paths(vault_data), warnings=warnings)]
    except team_adopted.AdoptionError:
        raise
    except Exception as exc:
        from nexgen_core.team_roles import TeamError
        if isinstance(exc, TeamError):
            return _fail(args, t("The role files are not valid:"), " ".join(exc.problems), 2)
        raise
    from nexgen_core.local_bots import declared_role_ids
    known.extend(sorted(declared_role_ids() - set(known)))
    if args.role not in known:
        return _fail(args, t("Unknown role {roles}. Roles: {known}", roles=args.role, known=", ".join(known)),
                     t("Check the pack or role name and run the command again."))
    bots = team_plan.read_orca().bots
    if bots is None:
        return _fail(args, t("Orca did not answer 'orca bot list', so the bot cannot be checked."),
                     t("Open Orca, then run the command again."), 1)
    found = team_adopted.matching(bots, args.bot)
    if not found:
        return _fail(args, t("Orca has no bot with the name or id {bot}.", bot=args.bot),
                     t("See the names and ids with 'orca bot list --json'."))
    if len(found) > 1:
        return _fail(args, t("More than one bot is called {bot}: {ids}", bot=args.bot,
                             ids=", ".join(str(b["id"]) for b in found)),
                     t("Run the command again with the id instead of the name."))
    name = str(found[0].get("name") or found[0]["id"])
    adopted = team_adopted.load()
    after = {**adopted, args.role: {"id": str(found[0]["id"]), "name": name}}
    return _settle(args, adopted, after, t("{bot} now covers {role} on this machine.", bot=name, role=args.role),
                   t("Would record that {bot} covers {role} on this machine.", bot=name, role=args.role))


def cmd_team_adopt(args) -> int:
    """List, remove or record, as the options say."""
    if args.list:
        return _list(args)
    return _remove(args) if args.remove else _adopt(args)


def register(tsub) -> None:
    q = tsub.add_parser("adopt", help=t("Say that a bot Orca already has covers a role on this machine"))
    q.add_argument("--bot", help=t("Name or id of the bot, as 'orca bot list' shows it"))
    q.add_argument("--role", help=t("The role the bot covers"))
    what = q.add_mutually_exclusive_group()
    what.add_argument("--list", action="store_true", help=t("List the adopted bots"))
    what.add_argument("--remove", action="store_true", help=t("Forget the adopted bot of a role"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_team_adopt)
