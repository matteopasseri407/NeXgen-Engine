"""`nexgen space`: see the memory spaces and change who gets them, from a keyboard or from a bot.

One job: turn the arguments into one registry change (`spaces.changes`), write it, align this computer at once and
print the result with what is left for a person. A bot never creates, receives or prints a token.
"""
from __future__ import annotations

from collections.abc import Callable

from nexgen_core import apply_change, deposit_env
from nexgen_core.cli import machine_out, switch
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, resolve_engine_root, resolve_state_dir, resolve_vault_data
from nexgen_core.spaces import changes, edit, env_names, load, node
from nexgen_core.spaces.reader import SpacesError
from nexgen_core.vault_readonly import readonly_reason


def registry_path():
    return node.registry_path(mcp_manifest(resolve_vault_data()))


def _fail(args, error: str, remedy: str, code: int = 2) -> int:
    if args.json:
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error)
        print(remedy)
    return code


def _invalid(args, exc: SpacesError) -> int:
    return _fail(args, str(exc), exc.problems[0].remedy)


def _align(skills: bool) -> Callable[[], dict]:
    """Write this computer's connectors again (and its skill views when a role changed)."""
    def align() -> dict:
        # An address typed with 'nexgen secret set' is in the deposit: the render needs it in this process.
        deposit_env.load_deposit_into_environment()
        outcome = apply_change.align_mcp(None)
        if skills and outcome["applied"]:
            views = apply_change.align_skills()
            return outcome if views["applied"] else views
        return outcome
    return align


def _publishes_here() -> bool:
    """Whether 'nexgen vault push' works on this computer: the same question the publisher asks."""
    return not readonly_reason(resolve_vault_data(), engine_root=resolve_engine_root())


def apply_registry_change(args, change: Callable[[str], str], *, done: str, subject: dict, skills: bool = False) -> int:
    """Write one change of the registry, align, and say what a person still has to do."""
    path = registry_path()
    try:
        old, new = edit.write(path, change, state_dir=resolve_state_dir(), dry_run=args.dry_run)
        steps = changes.next_steps(old, new, publishes_here=_publishes_here()) if new != old else []
    except edit.ChangeError as exc:
        return _fail(args, str(exc), exc.remedy)
    except SpacesError as exc:
        return _invalid(args, exc)
    except Exception as exc:  # noqa: BLE001 - a lock or disk fault is reported, never a traceback
        return _fail(args, t("The registry was not written ({error}).", error=exc), t("Run the command again."))
    changed = new != old
    payload = {**subject, "changed": changed, "needs_sync": changed, "dry_run": args.dry_run,
               "path": str(path), "next_steps": steps}
    if not changed:
        message = t("Nothing to change: it is already so.")
    elif args.dry_run:
        message = t("dry run (nothing written): {done}", done=done)
    else:
        message = done
    for step in steps:
        message += "\n  - " + t("[{where}] {what}", where=step["where"], what=step["what"])
        if step["command"]:
            message += f"\n      {step['command']}"
    return switch.settle(args, 0, message, payload, _align(skills), what=t("this computer"), error_remedy="")


def cmd_add(args) -> int:
    connector = args.connector or f"vault-{args.space}"
    return apply_registry_change(
        args, lambda text: changes.add(text, args.space, title=args.title, connector=connector,
                                       repo=args.repo or connector, port=args.port, nodes=list(args.node or [])),
        done=t("Space '{name}' added.", name=args.space), subject={"space": args.space})


def cmd_remove(args) -> int:
    return apply_registry_change(args, lambda text: changes.remove(text, args.space),
                                 done=t("Space '{name}' removed from the registry.", name=args.space),
                                 subject={"space": args.space})


def cmd_grant(args) -> int:
    access = "read" if args.read_only else "write"
    return apply_registry_change(
        args, lambda text: changes.grant(text, args.space, args.computer, read_only=args.read_only),
        done=t("'{computer}' now gets '{name}' ({access}).", computer=args.computer, name=args.space, access=access),
        subject={"space": args.space, "computer": args.computer, "access": access})


def cmd_revoke(args) -> int:
    return apply_registry_change(
        args, lambda text: changes.revoke(text, args.space, args.computer),
        done=t("'{computer}' no longer gets '{name}'.", computer=args.computer, name=args.space),
        subject={"space": args.space, "computer": args.computer})


def _space_row(registry, name: str, computer: str) -> dict:
    space = registry.spaces[name]
    grant = registry.grant(name, computer)
    return {"space": name, "title": space.title, "connector": space.connector, "repo": space.repo, "port": space.port,
            "nodes": space.nodes if isinstance(space.nodes, str) else list(space.nodes),
            "read_only_nodes": list(space.read_only_nodes), "access_here": grant[0] if grant else None}


def cmd_list(args) -> int:
    try:
        registry = load(registry_path())
    except SpacesError as exc:
        return _invalid(args, exc)
    computer = node.computer_name()
    rows = [_space_row(registry, name, computer) for name in registry.spaces] if registry else []
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "computer": computer, "registry": registry is not None,
                          "spaces": rows})
        return 0
    if not registry:
        print(t("No spaces registry: one Vault for every computer, as before."))
        return 0
    print(t("This computer is '{computer}'.", computer=computer))
    for row in rows:
        print(f"  {row['space']:<18} {row['access_here'] or '-':<6} {row['title']}")
    return 0


def cmd_show(args) -> int:
    try:
        registry = load(registry_path())
    except SpacesError as exc:
        return _invalid(args, exc)
    if not registry or args.space not in registry.spaces:
        return _fail(args, t("There is no space named '{name}'.", name=args.space), t("Run 'nexgen space list' to see them."))
    row = _space_row(registry, args.space, node.computer_name())
    grants = {name: registry.grant(args.space, name) for name in registry.computers()}
    row["computers"] = [{"computer": name, "access": g[0], "from": g[1]} for name, g in grants.items() if g]
    row["address_variable"], row["token_variable"] = env_names(args.space)
    if args.json:
        machine_out.emit({"ok": True, "changed": False, **row})
        return 0
    print(f"{args.space}: {row['title']} ({row['connector']}, {row['repo']}, {row['port']})")
    if row["nodes"] == "all":
        print("  " + t("Given to every computer."))
    for item in row["computers"]:
        print(f"  {item['computer']}: {item['access']} ({item['from']})")
    print("  " + t("Keys on a computer that gets it: {url}, {token}", url=row["address_variable"], token=row["token_variable"]))
    return 0


def write_options(parser) -> None:
    machine_out.add_write_options(parser)
    switch.add_no_sync(parser)


def _verb(ssub, name: str, func, help_text: str, *positionals: str):
    q = ssub.add_parser(name, help=help_text)
    for positional in positionals:
        q.add_argument(positional)
    q.set_defaults(func=func)
    return q


def register(sub) -> None:
    p = sub.add_parser("space", help=t("Memory spaces: which computers read and write which notes"))
    ssub = p.add_subparsers(dest="space_command", metavar="verb")
    p.set_defaults(func=lambda a: (p.print_help(), 0)[1])
    for q in (_verb(ssub, "list", cmd_list, t("List the spaces and this computer's access")),
              _verb(ssub, "show", cmd_show, t("One space: who gets it and which keys it needs"), "space")):
        q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    add = _verb(ssub, "add", cmd_add, t("Declare a new space"), "space")
    add.add_argument("--title", required=True, help=t("What the space holds, in a few words"))
    add.add_argument("--connector", help=t("MCP connector name (default: vault-<space>)"))
    add.add_argument("--repo", help=t("Repository on the server (default: the connector name)"))
    add.add_argument("--port", type=int, help=t("Server port (default: the next free one)"))
    add.add_argument("--node", action="append", metavar="COMPUTER", help=t("A computer that gets it (repeatable)"))
    grant = _verb(ssub, "grant", cmd_grant, t("Give a computer a space"), "space", "computer")
    grant.add_argument("--read-only", action="store_true", help=t("It may read, not write"))
    for q in (add, grant, _verb(ssub, "remove", cmd_remove, t("Remove a space from the registry"), "space"),
              _verb(ssub, "revoke", cmd_revoke, t("Take a space from a computer"), "space", "computer")):
        write_options(q)
