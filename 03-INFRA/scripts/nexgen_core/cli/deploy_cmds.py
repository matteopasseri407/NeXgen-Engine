"""The deploy verb: rebuild a stack on the machine that runs it.

One job: offer `nexgen deploy vault-mcp` on the server role, and refuse it
everywhere else with the command that belongs there instead. The work itself is
`nexgen_core.deploy.vault_mcp`; this module only decides who may ask.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_engine_root, resolve_state_dir, resolve_vault_data


def register(sub) -> None:
    p = sub.add_parser("deploy", help=t("Rebuild the stack this machine runs from the engine it just updated"))
    ssub = p.add_subparsers(dest="deploy_command", metavar="stack")

    q = ssub.add_parser("vault-mcp", help=t("Rebuild the vault write door, probe it, and roll it back if it fails"))
    q.add_argument(
        "--source", metavar="DIR", default=None,
        help=t("The directory the container is built from, when it is not this engine's own deploy/vault-mcp"),
    )
    q.add_argument(
        "--space", metavar="NAME", default=None,
        help=t("Deploy one space of spaces.yaml; without it, every space (or the single instance)"),
    )
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_vault_mcp)

    p.set_defaults(func=lambda a: _usage(p))


def _usage(parser) -> int:
    parser.print_help()
    return 0


def cmd_vault_mcp(args) -> int:
    """Deploy one service, or say why this is not the machine for it."""
    from nexgen_core import roles
    from nexgen_core.deploy import vault_mcp

    engine_root = resolve_engine_root()
    role = roles.declared_role(vault_root=resolve_vault_data())
    if role != roles.SERVER_ROLE:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(t("This machine is not declared as a server."),
                                                 t("On this machine, use 'nexgen stack up'.")))
            return 2
        print(t(
            "'nexgen deploy' rebuilds the stack on the server that runs it; this machine is {role}.",
            role=role or t("not declared"),
        ))
        print(t("On a machine that runs the connectors itself, use 'nexgen stack up': it does not need a rebuild."))
        return 2
    from nexgen_core.deploy import space_deploy

    if getattr(args, "space", None) is not None or space_deploy.has_registry(resolve_vault_data()):
        return _cmd_spaces(args, engine_root, resolve_vault_data())
    if getattr(args, "dry_run", False):
        payload = {"ok": True, "changed": False, "dry_run": True, "service": vault_mcp.SERVICE,
                   "source": str(args.source) if args.source else None}
        if getattr(args, "json", False):
            machine_out.emit(payload)
        else:
            print(t("Would rebuild {service}", service=vault_mcp.SERVICE))
        return 0
    try:
        result = vault_mcp.deploy(
            engine_root,
            source=None if args.source is None else Path(args.source),
            state_dir=resolve_state_dir(),
        )
    except vault_mcp.DeployError as exc:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(str(exc), t("Check the deployment and retry.")))
            return 1
        print(f"{exc}")
        return 1
    if getattr(args, "json", False):
        machine_out.emit({"ok": True, "changed": True, "service": vault_mcp.SERVICE,
                          "commit": result.commit, "backup": str(result.backup)})
        return 0
    print(t("{service} is on engine commit {commit} (previous source kept in {backup})",
            service=vault_mcp.SERVICE, commit=result.commit, backup=result.backup))
    return 0


def _refuse(args, error: str) -> int:
    """A deploy that could not be done, in the form the caller asked for."""
    if args.json:
        machine_out.emit(machine_out.failure(error, t("Check the deployment and retry.")))
    else:
        print(error)
    return 1


def _cmd_spaces(args, engine_root: Path, vault_data: Path) -> int:
    """One instance per space of the registry: preview them, or deploy them in order."""
    from nexgen_core.deploy import space_deploy, vault_mcp

    done: list = []
    try:
        if args.dry_run:
            return _show_plan(args, space_deploy.plan(engine_root, vault_data, args.space))
        space_deploy.deploy_spaces(
            engine_root, vault_data, only=args.space, done=done,
            source=None if args.source is None else Path(args.source), state_dir=resolve_state_dir(),
            out=(lambda _line: None) if args.json else print,
        )
    except vault_mcp.DeployError as exc:
        return _refuse(args, str(exc))
    spaces = [{"space": name, "commit": result.commit, "backup": str(result.backup)} for name, result in done]
    if args.json:
        machine_out.emit({"ok": True, "changed": True, "service": vault_mcp.SERVICE, "spaces": spaces})
        return 0
    for item in spaces:
        print(t("Space '{space}' is on engine commit {commit}", space=item["space"], commit=item["commit"]))
    return 0


def _show_plan(args, plan: list[dict]) -> int:
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "dry_run": True, "service": "vault-mcp", "spaces": plan})
        return 0
    for item in plan:
        print(t("Would rebuild space '{space}': container {container}, port {port}, repository {repository}",
                space=item["space"], container=item["container"], port=item["port"], repository=item["repository"]))
    return 0
