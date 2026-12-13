"""What a spaces registry says, once it has been read and checked.

One job: answer "which computer gets which space, read or write" from the data alone, with the same rule for the
computer that renders its connectors and for the server that creates the tokens. No file is read here.

The rule, most specific first:

1. the space lists the computer in `read_only_nodes`: read;
2. the space lists it in `nodes`: write;
3. the computer's role lists the space under `write` or `read`: that;
4. the space says `nodes: all`: write;
5. otherwise the computer does not get the space.
"""
from __future__ import annotations

from dataclasses import dataclass, field

READ = "read"
WRITE = "write"
ALL = "all"
#: The company brain: it keeps the connector and the variable names an installation already has.
COMMON = "common"


def env_names(space: str) -> tuple[str, str]:
    """The (address, token) variable names of a space: `VAULT_<SPACE>_URL` and `_TOKEN`."""
    stem = "LIBRARY" if space == COMMON else space.upper().replace("-", "_")
    return f"VAULT_{stem}_URL", f"VAULT_{stem}_TOKEN"


def same_computer(listed: str, computer: str) -> bool:
    """Whether a name written in the registry is this computer: case apart, with or without the domain."""
    wanted = listed.casefold()
    return wanted in (computer.casefold(), computer.casefold().split(".")[0])


def lists_computer(names: tuple[str, ...], computer: str) -> bool:
    return any(same_computer(name, computer) for name in names)


@dataclass(frozen=True)
class Space:
    name: str
    title: str
    connector: str
    repo: str
    port: int
    nodes: tuple[str, ...] | str  #: computer names, or `all`
    read_only_nodes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Role:
    """A role of the registry: the same `spaces`, `mcp` and `skills` keys a team role file uses."""

    name: str
    read: tuple[str, ...] = ()
    write: tuple[str, ...] = ()
    mcp: tuple[str, ...] | None = None  #: None: the role does not narrow the MCP servers
    skills: tuple[str, ...] | None = None  #: None: the role does not narrow the skills


@dataclass(frozen=True)
class Registry:
    spaces: dict[str, Space]
    roles: dict[str, Role] = field(default_factory=dict)
    assigned: dict[str, tuple[str, ...]] = field(default_factory=dict)  #: computer name -> role names

    def roles_of(self, computer: str) -> tuple[Role, ...]:
        """The roles assigned to this computer, in registry order."""
        for listed, names in self.assigned.items():
            if same_computer(listed, computer):
                return tuple(self.roles[name] for name in names if name in self.roles)
        return ()

    def role_of(self, computer: str) -> Role | None:
        """The first role, for callers that only need one role's descriptive metadata."""
        return next(iter(self.roles_of(computer)), None)

    def grant(self, space: str, computer: str) -> tuple[str, str] | None:
        """(`read` or `write`, where it comes from: `listed`, `role` or `all`), or None."""
        entry = self.spaces[space]
        if lists_computer(entry.read_only_nodes, computer):
            return READ, "listed"
        if entry.nodes != ALL and lists_computer(entry.nodes, computer):
            return WRITE, "listed"
        roles = self.roles_of(computer)
        if any(space in role.write for role in roles):
            return WRITE, "role"
        if any(space in role.read for role in roles):
            return READ, "role"
        return (WRITE, ALL) if entry.nodes == ALL else None

    def access(self, computer: str) -> dict[str, str]:
        """space name -> `read` or `write`, for the spaces this computer gets."""
        found = {name: self.grant(name, computer) for name in self.spaces}
        return {name: grant[0] for name, grant in found.items() if grant}

    def computers(self) -> list[str]:
        """Every computer the registry names, once each."""
        names = list(self.assigned)
        for space in self.spaces.values():
            names += [*(() if space.nodes == ALL else space.nodes), *space.read_only_nodes]
        seen: dict[str, str] = {}
        for name in names:
            seen.setdefault(name.casefold(), name)
        return sorted(seen.values(), key=str.casefold)
