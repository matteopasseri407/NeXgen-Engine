"""The changes a person or a bot may ask of the registry, and what is then left for a keyboard.

One job: for each of add, remove, grant, revoke, assign and unassign, check the request against the registry,
return the new text, and list the steps no bot does: a token is created on the server and typed at the keyboard
of the computer, so nothing here creates, reads or prints one.
"""
from __future__ import annotations

from nexgen_core.i18n import t
from nexgen_core.spaces import edit, reader
from nexgen_core.spaces.edit import ChangeError
from nexgen_core.spaces.model import ALL, COMMON, READ, WRITE, Registry, env_names, lists_computer, same_computer

FIRST_PORT = 8787
_HEADER = ("# Memory spaces: which computers read and write which notes. See docs/spaces.md.\n"
           "spaces:\n"
           "  common:\n"
           "    title: Company knowledge\n"
           "    connector: vault-library\n"
           "    repo: knowledge-vault\n"
           f"    port: {FIRST_PORT}\n"
           "    nodes: all\n")


def _registry(text: str) -> Registry:
    if not text.strip():
        raise ChangeError(t("There is no spaces registry yet."), t("Create the first space with 'nexgen space add <name> --title <title>'."))
    return reader.parse(text)


def _space(registry: Registry, name: str):
    if name not in registry.spaces:
        raise ChangeError(t("There is no space named '{name}'.", name=name),
                          t("Run 'nexgen space list' to see them."))
    return registry.spaces[name]


def _computer(name: str) -> str:
    if not reader.COMPUTER_RE.fullmatch(name or ""):
        raise ChangeError(t("'{name}' is not a computer name", name=name), t("use the name the computer prints with 'hostname'"))
    return name


def add(text: str, name: str, *, title: str, connector: str, repo: str, port: int | None,
        nodes: list[str]) -> str:
    """A new space; the first one also writes the company space every computer already has."""
    text = text if text.strip() else _HEADER
    registry = reader.parse(text)
    if not reader.NAME_RE.fullmatch(name or ""):
        raise ChangeError(t("'{name}' is not a space name", name=name), t("use lowercase letters, digits and dashes"))
    if name in registry.spaces:
        if name == COMMON:
            return text
        raise ChangeError(t("The space '{name}' already exists.", name=name), t("Run 'nexgen space show {name}'.", name=name))
    for computer in nodes:
        _computer(computer)
    port = port or max([FIRST_PORT - 1, *(s.port for s in registry.spaces.values())]) + 1
    lines = [f"  {name}:", f"    title: {_scalar(title)}", f"    connector: {_scalar(connector)}",
             f"    repo: {_scalar(repo)}", f"    port: {port}", f"    nodes: [{', '.join(nodes)}]"]
    return edit.add_space(text, lines)


def _scalar(value: str) -> str:
    """A YAML value on one line: bare when it reads back the same, quoted otherwise."""
    import json

    import yaml

    try:
        plain = yaml.safe_load(f"k: {value}") == {"k": value}
    except yaml.YAMLError:  # nexgen: allow reason="a value YAML cannot read bare is written quoted"
        plain = False
    return value if plain else json.dumps(value, ensure_ascii=False)


def remove(text: str, name: str) -> str:
    registry = _registry(text)
    _space(registry, name)
    if name == COMMON:
        raise ChangeError(t("The company space '{name}' cannot be removed.", name=name),
                          t("Limit who gets it by writing its 'nodes:' list in spaces.yaml."))
    used = sorted(r.name for r in registry.roles.values() if name in (*r.read, *r.write))
    if used:
        raise ChangeError(t("Role {roles} still lists the space '{name}'.", roles=", ".join(used), name=name),
                          t("Take it out of those roles in spaces.yaml, then remove the space."))
    return edit.remove_space(text, name)


def _without(names: tuple[str, ...], computer: str) -> list[str]:
    return [n for n in names if not same_computer(n, computer)]


def grant(text: str, name: str, computer: str, *, read_only: bool) -> str:
    """Give one computer one space: it moves to the list that says how."""
    space = _space(_registry(text), name)
    _computer(computer)
    nodes = () if space.nodes == ALL else space.nodes
    listed_read, listed_write = lists_computer(space.read_only_nodes, computer), lists_computer(nodes, computer)
    if read_only:
        if not listed_read:
            text = edit.set_computers(text, name, "read_only_nodes", [*space.read_only_nodes, computer])
        if listed_write:
            text = edit.set_computers(text, name, "nodes", _without(nodes, computer))
        return text
    if listed_read:
        text = edit.set_computers(text, name, "read_only_nodes", _without(space.read_only_nodes, computer))
    if space.nodes != ALL and not listed_write:
        text = edit.set_computers(text, name, "nodes", [*nodes, computer])
    return text


def revoke(text: str, name: str, computer: str) -> str:
    """Take one space from one computer; refused when something else would still give it."""
    registry = _registry(text)
    space = _space(registry, name)
    _computer(computer)
    if space.nodes == ALL:
        raise ChangeError(t("The space '{name}' is given to every computer.", name=name),
                          t("Replace 'nodes: all' with the list of computers in spaces.yaml, then revoke."))
    roles = registry.roles_of(computer)
    role = next((role for role in roles if name in (*role.read, *role.write)), None)
    if role:
        raise ChangeError(t("'{computer}' gets '{name}' from its role '{role}'.", computer=computer, name=name, role=role.name),
                          t("Change its role with 'nexgen role assign' or 'nexgen role unassign'."))
    for key, names in (("nodes", space.nodes), ("read_only_nodes", space.read_only_nodes)):
        if lists_computer(names, computer):
            text = edit.set_computers(text, name, key, _without(names, computer))
    return text


def _listed(registry: Registry, computer: str) -> str:
    """The way `nodes:` already writes this computer, so one computer never gets two lines."""
    return next((name for name in registry.assigned if same_computer(name, computer)), computer)


def assign(text: str, computer: str, role: str | None) -> str:
    """Add one role to a computer without removing its existing roles."""
    registry = _registry(text)
    _computer(computer)
    current = registry.roles_of(computer)
    if role is None:
        return text
    if role not in registry.roles:
        raise ChangeError(t("There is no role named '{role}' in spaces.yaml.", role=role),
                          t("Declare it under 'roles:' first. Declared: {known}", known=", ".join(registry.roles) or "-"))
    if any(item.name == role for item in current):
        return text
    return edit.assign(text, _listed(registry, computer), [item.name for item in current] + [role])


def unassign(text: str, computer: str, role: str | None = None) -> str:
    """Remove one named role, or all roles when the caller omits its name."""
    registry = _registry(text)
    _computer(computer)
    current = registry.roles_of(computer)
    if role is None:
        return edit.assign(text, _listed(registry, computer), None) if current else text
    if role not in registry.roles:
        raise ChangeError(t("There is no role named '{role}' in spaces.yaml.", role=role),
                          t("Declare it under 'roles:' first. Declared: {known}", known=", ".join(registry.roles) or "-"))
    remaining = [item.name for item in current if item.name != role]
    if len(remaining) == len(current):
        return text
    return edit.assign(text, _listed(registry, computer), remaining or None)


def _step(where: str, what: str, command: str | None = None) -> dict:
    return {"where": where, "what": what, "command": command}


def _server_token(verb: str, space: str, computer: str, access: str = WRITE) -> str:
    """The server's own administrator command; only a person at the server's keyboard runs `add`."""
    flag = " --read-only" if verb == "add" and access == READ else ""
    return f"python -m vault_mcp_server.admin {verb} --space {space} --id {computer.lower()}{flag}"


def _given(space: str, computer: str, access: str, replaces: bool) -> list[dict]:
    url, token = env_names(space)
    old = [_step("server", t("first revoke the old token: its access changes"),
                 _server_token("revoke", space, computer))] if replaces else []
    return old + [
        _step("server", t("create the token of '{computer}' for the space '{space}' ({access})", computer=computer,
                          space=space, access=access), _server_token("add", space, computer, access)),
        _step(computer, t("type the space's address at this computer's keyboard"), f"nexgen secret set {url} --this-host"),
        _step(computer, t("type the token at this computer's keyboard, never in a chat"), f"nexgen secret set {token} --this-host"),
        _step(computer, t("align it once the Vault has arrived"), "nexgen sync"),
    ]


def _taken(space: str, computer: str) -> list[dict]:
    url, token = env_names(space)
    return [
        _step("server", t("revoke the token of '{computer}' for the space '{space}': until then it still opens it",
                          computer=computer, space=space), _server_token("revoke", space, computer)),
        _step(computer, t("remove the token from this computer"), f"nexgen secret remove {token}"),
        _step(computer, t("remove the address from this computer"), f"nexgen secret remove {url}"),
    ]


def _publish_step(publishes_here: bool) -> dict:
    """How the new registry leaves: a server's copy never publishes, so there the change is made elsewhere."""
    if publishes_here:
        return _step("here", t("publish the Vault so the other computers receive the registry"), "nexgen vault push")
    return _step("another computer",
                 t("this computer does not publish from its copy of the Vault, so what was written here reaches "
                   "nobody: run the same command on a computer that publishes the Vault, then there"),
                 "nexgen vault push")


def next_steps(old: str, new: str, *, publishes_here: bool = True) -> list[dict]:
    """What a person still has to do after the registry went from `old` to `new`."""
    before = reader.parse(old) if old.strip() else Registry({})
    after = reader.parse(new) if new.strip() else Registry({})
    # Publishing comes first: the server's token command reads the registry it has received.
    steps = [_publish_step(publishes_here)] if new != old else []
    steps += [_step("server", t("create the note repository and its server instance for '{space}' (port {port})",
                               space=name, port=space.port), f"nexgen deploy vault-mcp --space {name}")
             for name, space in after.spaces.items() if name not in before.spaces and name != COMMON]
    steps += [_step("server", t("stop the server instance of '{space}'; its repository stays", space=name))
              for name in before.spaces if name not in after.spaces]
    for computer in sorted({*before.computers(), *after.computers()}, key=str.casefold):
        had, has = before.access(computer), after.access(computer)
        for space, access in has.items():
            if space != COMMON or before.spaces:
                if had.get(space) != access:
                    steps += _given(space, computer, access, replaces=space in had)
        for space in had:
            if space not in has:
                steps += _taken(space, computer)
    return steps
