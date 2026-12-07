"""The verbs on the local stack: start, stop, see how it's doing.

The full install is no longer just "get a server": the connectors that run as
containers can run on the machine of whoever's using them, and these commands
are how you get them without knowing what a tunnel is.
"""
from __future__ import annotations

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_engine_root


def register(sub) -> None:
    p = sub.add_parser("stack", aliases=["stacks"], help=t("The connector services, on this machine"))
    ssub = p.add_subparsers(dest="stack_command", metavar="verb")

    q = ssub.add_parser("up", help=t("Start the services and configure the connectors"))
    q.add_argument("services", nargs="*", help=t("Only some services, instead of all of them"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_up)

    q = ssub.add_parser("down", help=t("Stop the services, leaving the data intact"))
    q.add_argument("services", nargs="*")
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_down)

    q = ssub.add_parser("status", help=t("Which services are responding"))
    q.set_defaults(func=cmd_status)

    q = ssub.add_parser("logs", help=t("The last lines of a service that won't start"))
    q.add_argument("service")
    q.add_argument("-n", "--lines", type=int, default=50)
    q.set_defaults(func=cmd_logs)

    p.set_defaults(func=lambda a: _usage(p))


def _usage(parser) -> int:
    parser.print_help()
    return 0


def _preview_up(args) -> int:
    """List the services a start would request, without starting them."""
    from nexgen_core.stack import runner

    try:
        services = runner.selected(args.services or None)
    except runner.StackError as exc:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(str(exc), t("Choose a known service.")))
        else:
            print(str(exc))
        return 1
    names = [service.name for service in services]
    if getattr(args, "json", False):
        machine_out.emit({"ok": True, "changed": False, "dry_run": True, "services": names})
    else:
        print(t("Would start: {names}", names=", ".join(names)))
    return 0


def cmd_up(args) -> int:
    from nexgen_core.stack import runner, secrets
    from nexgen_core.stack.services import SERVICES, env_file

    if getattr(args, "dry_run", False):
        return _preview_up(args)
    if getattr(args, "json", False):
        args.json = False
        code, out, err = machine_out.run_quietly(lambda: cmd_up(args))
        return machine_out.finish(code, {"changed": True if code == 0 else None, "actions": out.splitlines()},
                                  error=machine_out.first_line(err, out),
                                  remedy=t("Check the services and retry."))

    engine_root = resolve_engine_root()
    try:
        actions = runner.up(engine_root, args.services or None)
    except runner.StackError as exc:
        print(f"{exc}")
        return 1

    for action in actions:
        print(f"  ✓ {action}")

    # The connectors only mount themselves if the workstation knows where to find them.
    env_values = secrets.read_env_file(env_file(engine_root))
    target = secrets.workstation_env_path()
    # One file holds every service's variables: starting a single service may
    # only rewrite that service's exports, or the running ones lose theirs.
    exports: dict[str, str] = secrets.read_env_file(target) if args.services else {}
    for service in SERVICES:
        if args.services and service.name not in args.services:
            continue
        resolved = secrets.resolve_exports(service.exports, service.port, env_values)
        for name in service.exports:
            if name not in resolved:
                # An export whose secret is gone must disappear, not point at nothing.
                exports.pop(name, None)
        exports.update(resolved)

    secrets.write_workstation_env(target, exports)
    print("  ✓ " + t("Connector variables written to {target}", target=target))
    print("\n" + t("Reopen your session (or export those variables), then run: nexgen sync"))
    return 0


def _down_json(args) -> int:
    """`stack down` as one object: what would stop, or what stopped and what refused to."""
    from nexgen_core.stack import runner

    dry = getattr(args, "dry_run", False)
    stubborn: list[str] = []
    try:
        names = [service.name for service in runner.selected(args.services or None)]
        actions = [] if dry else runner.down(resolve_engine_root(), args.services or None, stubborn)
    except runner.StackError as exc:
        machine_out.emit(machine_out.failure(str(exc), t("Run 'nexgen stack status' to see the services and Docker."), dry_run=dry))
        return 1
    payload = {"changed": not dry and len(stubborn) < len(names), "dry_run": dry, "services": names, "actions": actions}
    if stubborn:
        payload["not_stopped"] = stubborn
    return machine_out.finish(
        1 if stubborn else 0, payload, error=t("Some services did not stop: {names}", names=", ".join(stubborn)),
        remedy=t("Run 'nexgen stack status' to see the services and Docker."))


def cmd_down(args) -> int:
    from nexgen_core.stack import runner

    if getattr(args, "json", False):
        return _down_json(args)
    if getattr(args, "dry_run", False):
        try:
            names = [service.name for service in runner.selected(args.services or None)]
        except runner.StackError as exc:
            print(f"{exc}")
            return 1
        print(t("Would stop: {names}. Nothing was changed.", names=", ".join(names)))
        return 0
    try:
        actions = runner.down(resolve_engine_root(), args.services or None)
    except runner.StackError as exc:
        print(f"{exc}")
        return 1
    for action in actions:
        print(f"  ✓ {action}")
    return 0


def cmd_status(args) -> int:
    from nexgen_core.stack import runner

    rows = runner.status(resolve_engine_root())
    down_count = 0
    for name, alive, where in rows:
        label = t("running") if alive else t("not running")
        print(f"  {label:<10}  {name:<14} {where}")
        if not alive:
            down_count += 1
    if down_count:
        print("\n" + t(
            "{down} of {total} services are not answering. Start them with: nexgen stack up",
            down=down_count, total=len(rows),
        ))
    return 1 if down_count == len(rows) else 0


def cmd_logs(args) -> int:
    from nexgen_core.stack import runner

    try:
        print(runner.logs(resolve_engine_root(), args.service, args.lines))
    except runner.StackError as exc:
        print(f"{exc}")
        return 1
    return 0
