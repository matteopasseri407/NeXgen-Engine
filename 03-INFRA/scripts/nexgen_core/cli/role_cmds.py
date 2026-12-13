# nexgen: one-job reason="say which role this machine was configured with, and record it when a person asks"
"""The machine's role, as the engine recorded it.

One job: read and write the record that says whether this machine is the
always-on server or a workstation, and, where a spaces registry exists, which
of its roles each computer has (`role assign`: spaces, MCP servers, skills).

The record exists because the rest of the engine cannot ask the installer a
question later: a checkout of the Vault that is only a reader (the clone on a
server) is decided from the role, and `nexgen deploy` runs only where the role
says server. `nexgen role set server` is the one command that records it.

It never guesses: `nexgen role` prints what is recorded and stops. A machine with
nothing recorded says so, and stays exactly as it was.
"""
from __future__ import annotations

from nexgen_core import roles
from nexgen_core.cli import machine_out, space_cmds
from nexgen_core.i18n import t
from nexgen_core.spaces import changes, load, node
from nexgen_core.spaces.reader import SpacesError


def _say_registry_role() -> None:
    """The role the spaces registry gives this computer, when there is a registry."""
    try:
        registry = load(space_cmds.registry_path())
    except SpacesError as exc:
        print(str(exc))
        return
    if registry is None:
        return
    computer = node.computer_name()
    assigned = registry.roles_of(computer)
    if len(assigned) == 1:
        print(t("The spaces registry gives '{computer}' the role: {role}", computer=computer, role=assigned[0].name))
    elif assigned:
        print(t("The spaces registry gives '{computer}' the roles: {roles}", computer=computer,
                roles=", ".join(role.name for role in assigned)))
    else:
        print(t("The spaces registry gives '{computer}' no role.", computer=computer))


def cmd_role_assign(args) -> int:
    """Give one computer a role of the registry (`unassign`: take it away)."""
    role = getattr(args, "role", None)
    done = (t("'{computer}' now has the role '{role}'.", computer=args.computer, role=role) if role
            else t("'{computer}' no longer has a role.", computer=args.computer))
    return space_cmds.apply_registry_change(
        args, lambda text: changes.assign(text, args.computer, role), done=done,
        subject={"computer": args.computer, "role": role}, skills=True)


def cmd_role_unassign(args) -> int:
    """Remove one named role or all roles when none is named."""
    role = getattr(args, "role", None)
    done = (t("'{computer}' no longer has the role '{role}'.", computer=args.computer, role=role) if role
            else t("'{computer}' no longer has a role.", computer=args.computer))
    return space_cmds.apply_registry_change(
        args, lambda text: changes.unassign(text, args.computer, role), done=done,
        subject={"computer": args.computer, "role": role}, skills=True)


def cmd_role(args) -> int:
    """Say which role this machine recorded, and where it was read from."""
    _say_registry_role()
    recorded = roles.declared_role()
    if recorded:
        print(t("This machine is recorded as: {role}", role=recorded))
        print(t("The record lives in {path}", path=roles.role_record_path()))
        return 0
    print(t("No role is recorded on this machine."))
    print(t("If this is the always-on server, record it with 'nexgen role set server'."))
    return 0


def cmd_role_set(args) -> int:
    """Record the role a person names, and say where it went."""
    dry_run = getattr(args, "dry_run", False)
    as_json = getattr(args, "json", False)
    if dry_run:
        if as_json:
            machine_out.emit({"ok": True, "changed": False, "dry_run": True, "role": args.role})
        else:
            print(t("Would record the role: {role}", role=args.role))
        return 0
    before = roles.declared_role() if as_json else None
    try:
        recorded = roles.declare_role(args.role)
    except ValueError as exc:
        if as_json:
            machine_out.emit(machine_out.failure(str(exc), t("Choose a known role.")))
            return 2
        print(str(exc))
        return 2
    if not recorded:
        if as_json:
            machine_out.emit(machine_out.failure(t("The role could not be recorded in {path}", path=roles.role_record_path()), t("Check the state directory permissions.")))
            return 1
        print(t("The role could not be recorded in {path}", path=roles.role_record_path()))
        return 1
    if as_json:
        machine_out.emit({"ok": True, "changed": before != args.role, "role": args.role,
                          "path": str(roles.role_record_path())})
        return 0
    print(t("Recorded the role: {role}", role=args.role))
    print(t("The record lives in {path}", path=roles.role_record_path()))
    return 0


def register(sub) -> None:
    p = sub.add_parser("role", help=t("Which role this machine runs, and how to record it"))
    rsub = p.add_subparsers(dest="role_command", metavar="role")
    p.set_defaults(func=cmd_role)

    q = rsub.add_parser("set", help=t("Record the role this machine runs"))
    q.add_argument("role", choices=list(roles.ROLES), help=t("The role to record"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_role_set)

    q = rsub.add_parser("assign", help=t("Add a role to a computer in the spaces registry"))
    q.add_argument("computer")
    q.add_argument("role")
    space_cmds.write_options(q)
    q.set_defaults(func=cmd_role_assign)

    q = rsub.add_parser("unassign", help=t("Remove one or all roles from a computer"))
    q.add_argument("computer")
    space_cmds.write_options(q)
    q.add_argument("role", nargs="?", help=t("Optional role to remove; omit it to remove all roles"))
    q.set_defaults(func=cmd_role_unassign)
