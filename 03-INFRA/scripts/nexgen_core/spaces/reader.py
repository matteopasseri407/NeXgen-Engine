"""The one reader of `spaces.yaml`: parse it, check it, and name the line and the remedy of what is wrong.

One job: turn the text into a `Registry` or raise `SpacesError`. The file decides who reads what, so an unknown
key or a repeated one is an error here instead of being skipped: a typo must never change an access in silence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from nexgen_core.config import MCP_SERVER_NAME_RE, ConfigError
from nexgen_core.i18n import t
from nexgen_core.spaces.model import ALL, Registry, Role, Space, env_names

FILE_NAME = "spaces.yaml"
NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,40}")
COMPUTER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")
#: A repository name becomes a folder on the server.
REPO_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_TOP = ("schema_version", "spaces", "roles", "nodes")
_SPACE = ("title", "connector", "repo", "port", "nodes", "read_only_nodes")
_ROLE = ("spaces", "mcp", "skills")


@dataclass(frozen=True)
class Problem:
    line: int
    message: str
    remedy: str


class SpacesError(ConfigError):
    """The registry is not valid; `problems` names each line and its remedy."""

    def __init__(self, path: Path | str, problems: list[Problem]):
        self.path, self.problems = path, problems
        super().__init__("; ".join(
            t("{path} line {line}: {message} ({remedy})", path=path, line=p.line, message=p.message, remedy=p.remedy)
            for p in problems))


class _Check:
    """The line of every key, and the problems found so far."""

    def __init__(self) -> None:
        self.lines: dict[tuple, int] = {}
        self.problems: list[Problem] = []

    def add(self, where: tuple, message: str, remedy: str) -> None:
        line = next((self.lines[where[:n]] for n in range(len(where), 0, -1) if where[:n] in self.lines), 1)
        self.problems.append(Problem(line, message, remedy))

    def walk(self, node, path: tuple = ()) -> None:
        if not isinstance(node, yaml.MappingNode):
            return
        for key, value in node.value:
            here = (*path, str(key.value))
            if here in self.lines:
                self.problems.append(Problem(key.start_mark.line + 1, t("'{key}' is written twice", key=key.value),
                                             t("keep one of the two")))
            self.lines[here] = key.start_mark.line + 1
            self.walk(value, here)

    def mapping(self, value, where: tuple, known: tuple[str, ...] | None = None) -> dict:
        """`value` as a mapping (empty when absent), refusing keys that are not `known`."""
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.add(where, t("'{key}' must be a block of 'name: value' lines", key=where[-1] if where else FILE_NAME),
                     t("indent its entries by two spaces"))
            return {}
        for key in value:
            if known is not None and key not in known:
                self.add((*where, str(key)), t("unknown key '{key}'", key=key),
                         t("use one of: {known}", known=", ".join(known)))
        return value

    def names(self, value, where: tuple) -> tuple[str, ...]:
        if value is None:
            return ()
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            self.add(where, t("'{key}' must be a list of names", key=where[-1]), t("write it as [name-1, name-2]"))
            return ()
        return tuple(v.strip() for v in value)

    def computers(self, value, where: tuple) -> tuple[str, ...]:
        found = self.names(value, where)
        for name in found:
            if not COMPUTER_RE.fullmatch(name):
                self.add(where, t("'{name}' is not a computer name", name=name), t("use the name the computer prints with 'hostname'"))
        return found


def _space(check: _Check, name: str, raw) -> Space | None:
    where = ("spaces", name)
    if not NAME_RE.fullmatch(name):
        check.add(where, t("'{name}' is not a space name", name=name), t("use lowercase letters, digits and dashes"))
        return None
    raw = check.mapping(raw, where, _SPACE)
    before = len(check.problems)
    for key in ("title", "connector", "repo"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            check.add((*where, key), t("space '{name}' has no '{key}'", name=name, key=key), t("add '{key}: ...' under it", key=key))
    connector = raw.get("connector")
    if isinstance(connector, str) and connector and not MCP_SERVER_NAME_RE.fullmatch(connector):
        check.add((*where, "connector"), t("'{name}' is not a connector name", name=connector), t("use letters, digits and dashes"))
    repo = raw.get("repo")
    if isinstance(repo, str) and repo.strip() and not REPO_RE.fullmatch(repo.strip()):
        check.add((*where, "repo"), t("'{name}' is not a repository name", name=repo), t("use letters, digits, dots, dashes and underscores"))
    port = raw.get("port")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
        check.add((*where, "port"), t("space '{name}' needs a port number", name=name), t("add 'port: 8788', one per space"))
    nodes = raw.get("nodes")
    if nodes is None:
        check.add((*where, "nodes"), t("space '{name}' does not say which computers get it", name=name),
                  t("add 'nodes: all', 'nodes: [office-1]' or 'nodes: []'"))
    nodes = ALL if nodes == ALL else check.computers(nodes, (*where, "nodes"))
    read_only = check.computers(raw.get("read_only_nodes"), (*where, "read_only_nodes"))
    if len(check.problems) > before:
        return None
    return Space(name, raw["title"].strip(), connector, raw["repo"].strip(), port, nodes, read_only)


def _unique(check: _Check, spaces: dict[str, Space]) -> None:
    """One connector, repository, port and pair of variable names per space."""
    for key, value_of in (("connector", lambda s: s.connector), ("repo", lambda s: s.repo),
                          ("port", lambda s: s.port), ("name", lambda s: env_names(s.name))):
        seen: dict = {}
        for name, space in spaces.items():
            other = seen.setdefault(value_of(space), name)
            if other != name:
                check.add(("spaces", name, key), t("spaces '{a}' and '{b}' have the same {key}", a=other, b=name,
                                                  key=t("variable names") if key == "name" else key),
                          t("give each space its own"))


def _role(check: _Check, name: str, raw, spaces: dict) -> Role:
    where = ("roles", name)
    raw = check.mapping(raw, where, _ROLE)
    access = check.mapping(raw.get("spaces"), (*where, "spaces"), ("read", "write"))
    lists = {key: check.names(access.get(key), (*where, "spaces", key)) for key in ("read", "write")}
    for key, listed in lists.items():
        for space in listed:
            if space not in spaces:
                check.add((*where, "spaces", key), t("role '{role}' names the unknown space '{space}'", role=name, space=space),
                          t("declare it under 'spaces:' or remove it from the role"))
    for space in set(lists["read"]) & set(lists["write"]):
        check.add((*where, "spaces", "read"), t("role '{role}' lists '{space}' under both read and write", role=name, space=space),
                  t("keep one of the two"))
    mcp, skills = (None if raw.get(key) is None else check.names(raw[key], (*where, key)) for key in ("mcp", "skills"))
    return Role(name, lists["read"], lists["write"], mcp, skills)


def _assigned(check: _Check, raw, roles: dict) -> dict[str, tuple[str, ...]]:
    found: dict[str, tuple[str, ...]] = {}
    for computer, value in check.mapping(raw, ("nodes",)).items():
        where = ("nodes", str(computer))
        if not isinstance(computer, str) or not COMPUTER_RE.fullmatch(computer):
            check.add(where, t("'{name}' is not a computer name", name=computer), t("use the name the computer prints with 'hostname'"))
        elif any(computer.casefold() == other.casefold() for other in found):
            check.add(where, t("'{key}' is written twice", key=computer), t("keep one of the two"))
        else:
            names = (value,) if isinstance(value, str) else tuple(value) if isinstance(value, list) and all(
                isinstance(role, str) for role in value) else ()
            if not names:
                check.add(where, t("computer '{computer}' must have one or more role names", computer=computer),
                          t("write one role or a list such as [lead, reviewer]"))
                continue
            for role in names:
                if role not in roles:
                    check.add(where, t("computer '{computer}' has the unknown role '{role}'", computer=computer, role=role),
                              t("declare it under 'roles:' or use one that is there"))
            if len(set(names)) != len(names):
                check.add(where, t("computer '{computer}' repeats a role", computer=computer), t("keep each role once"))
            if all(role in roles for role in names) and len(set(names)) == len(names):
                found[computer] = names
    return found


def parse(text: str, path: Path | str = FILE_NAME) -> Registry:
    """The registry written in `text`, or `SpacesError` naming every wrong line."""
    check = _Check()
    try:
        check.walk(yaml.compose(text, Loader=yaml.SafeLoader))
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise SpacesError(path, [Problem(mark.line + 1 if mark else 1, t("this is not valid YAML"),
                                         t("check the indentation and the punctuation of that line"))]) from exc
    data = check.mapping(data, (), _TOP)
    raw_spaces = check.mapping(data.get("spaces"), ("spaces",))
    if not raw_spaces and not check.problems:
        check.add(("spaces",), t("no space is declared"), t("declare at least one under 'spaces:', or delete the file"))
    read = {str(name): _space(check, str(name), raw) for name, raw in raw_spaces.items()}
    spaces = {name: space for name, space in read.items() if space}
    _unique(check, spaces)
    roles = {str(name): _role(check, str(name), raw, raw_spaces)
             for name, raw in check.mapping(data.get("roles"), ("roles",)).items()}
    assigned = _assigned(check, data.get("nodes"), roles)
    if check.problems:
        raise SpacesError(path, sorted(check.problems, key=lambda p: p.line))
    return Registry(spaces, roles, assigned)


def load(path: Path) -> Registry | None:
    """The registry at `path`; None when there is no file, which means: everything as without spaces."""
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise SpacesError(path, [Problem(1, t("the file cannot be read ({error})", error=type(exc).__name__),
                                         t("save it as UTF-8 text this user can read"))]) from exc
    return parse(text, path)
