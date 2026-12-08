"""What `orca.yaml` wants: the Orca plugins and bots a person's computers should have.

nexgen: one-job reason="read and check orca.yaml, and say which of its entries are for this computer"
One job: turn the file beside the MCP manifest into `Wanted`, or raise naming the line and the remedy.

An Orca account copies nothing between computers, so the Vault carries the list. It carries no bot memory (that
stays on each computer) and no secret. `computers` are computer names; `roles` are the roles `spaces.yaml`
assigns, or `server` and `workstation` as `nexgen role set` records them. With neither, an entry is for every
computer. A section that is absent is not managed; an unknown key is an error, never skipped. The engine's own
panel does not go here: `orca_panel` follows its version for `orca plan` and the doctor.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from nexgen_core import orca_panel
from nexgen_core import roles as machine_roles
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest
from nexgen_core.secret_shapes import PEM_BLOCK, PROVIDER_TOKEN
from nexgen_core.spaces import node
from nexgen_core.spaces.model import lists_computer
from nexgen_core.spaces.reader import Problem, SpacesError, _Check

FILE_NAME = "orca.yaml"
_TARGET = ("computers", "roles")
_PLUGIN = ("source", "version", *_TARGET)
_BOT = ("purpose", "agent", "model", "template", "skills", *_TARGET)
#: Values end up as arguments of the Orca command, which on Windows may be a batch file that re-reads these.
_UNSAFE = re.compile(r'["%^&|<>!\r\n]')
_URL_CREDENTIALS = re.compile(r"://[^/\s]+@")


class OrcaFileError(SpacesError):
    """`orca.yaml` is not valid; `problems` names each line and its remedy."""


@dataclass(frozen=True)
class Plugin:
    key: str  #: as `orca plugin list` prints it: `<publisher>.<id>`
    source: str  #: what `orca plugin install` takes
    version: str
    computers: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class Bot:
    name: str
    purpose: str
    agent: str
    model: str
    template: str
    skills: tuple[str, ...] = ()
    computers: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class Wanted:
    plugins: tuple[Plugin, ...] | None  #: None: the file does not manage plugins
    bots: tuple[Bot, ...] | None  #: None: the file does not manage bots


def file_path(vault_data: Path) -> Path:
    """Beside the MCP manifest, like `spaces.yaml`."""
    return mcp_manifest(Path(vault_data)).with_name(FILE_NAME)


def _text(check: _Check, raw: dict, key: str, where: tuple) -> str:
    """One value that is safe to hand to Orca, or "" (recording why when it is not)."""
    value = raw.get(key)
    if value is None:
        return ""
    at = (*where, key)
    if not isinstance(value, str) or not value.strip():
        check.add(at, t("'{key}' must be a text", key=key), t("write it in quotes"))
        return ""
    value = " ".join(value.split())
    _safe(check, value, at)
    return value


def _safe(check: _Check, value: str, where: tuple) -> None:
    if PROVIDER_TOKEN.search(value) or PEM_BLOCK.search(value) or _URL_CREDENTIALS.search(value):
        check.add(where, t("this looks like a secret"), t("remove it: this file never holds a key, a token or a password"))
    elif _UNSAFE.search(value) or value.startswith("-"):
        check.add(where, t("this value cannot be handed to Orca safely"),
                  t('leave out " % ^ & | < > ! and do not start it with a dash'))


def _target(check: _Check, raw: dict, where: tuple, known_roles: set[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    computers = check.computers(raw.get("computers"), (*where, "computers"))
    roles = check.names(raw.get("roles"), (*where, "roles"))
    for role in roles:
        if role not in known_roles:
            check.add((*where, "roles"), t("unknown role '{role}'", role=role),
                      t("use one of: {known}", known=", ".join(sorted(known_roles))))
    return computers, roles


def _plugin(check: _Check, key: str, raw, known_roles: set[str]) -> Plugin:
    where = ("plugins", key)
    _safe(check, key, where)
    panel = orca_panel.own()
    if panel and orca_panel.is_panel(key, panel):
        check.add(where, t("'{key}' is the engine's own panel", key=key),
                  t("leave it out: 'nexgen orca plan' and 'nexgen doctor' already follow its version"))
    raw = check.mapping(raw, where, _PLUGIN)
    computers, roles = _target(check, raw, where, known_roles)
    return Plugin(key, _text(check, raw, "source", where) or key,
                  _text(check, raw, "version", where).removeprefix("v"), computers, roles)


def _bot(check: _Check, name: str, raw, known_roles: set[str]) -> Bot:
    where = ("bots", name)
    _safe(check, name, where)
    raw = check.mapping(raw, where, _BOT)
    computers, roles = _target(check, raw, where, known_roles)
    skills = check.names(raw.get("skills"), (*where, "skills"))
    for skill in skills:
        _safe(check, skill, (*where, "skills"))
    purpose, template = (_text(check, raw, key, where) for key in ("purpose", "template"))
    if not purpose and not template:
        check.add(where, t("bot '{name}' has no purpose", name=name), t("add 'purpose: ...' (one sentence) or 'template: ...'"))
    return Bot(name, purpose, _text(check, raw, "agent", where), _text(check, raw, "model", where), template,
               skills, computers, roles)


def parse(text: str, path: Path | str = FILE_NAME, known_roles: set[str] = frozenset()) -> Wanted:
    """What the file wants, or `OrcaFileError` naming every wrong line."""
    check = _Check()
    try:
        check.walk(yaml.compose(text, Loader=yaml.SafeLoader))
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise OrcaFileError(path, [Problem(mark.line + 1 if mark else 1, t("this is not valid YAML"),
                                           t("check the indentation and the punctuation of that line"))]) from exc
    data = check.mapping(data, (), ("schema_version", "plugins", "bots"))
    sections: dict = {}
    for section, build in (("plugins", _plugin), ("bots", _bot)):
        entries = check.mapping(data.get(section), (section,))
        sections[section] = (tuple(build(check, str(name), raw, known_roles) for name, raw in entries.items())
                             if section in data else None)
    if check.problems:
        raise OrcaFileError(path, sorted(check.problems, key=lambda p: p.line))
    return Wanted(sections["plugins"], sections["bots"])


def computer_roles(vault_data: Path, computer: str) -> set[str]:
    """The roles of this computer: the one `spaces.yaml` assigns and the one `nexgen role set` recorded."""
    registry = node.registry_of_vault(vault_data)
    assigned = registry.role_of(computer) if registry else None
    return {name for name in (assigned.name if assigned else None,
                              machine_roles.declared_role(vault_root=vault_data)) if name}


def load(vault_data: Path) -> Wanted | None:
    """The file of this Vault; None when there is none, which means: nothing to align."""
    path = file_path(vault_data)
    if not path.is_file():
        return None
    registry = node.registry_of_vault(vault_data)
    known = set(machine_roles.ROLES) | set(registry.roles if registry else ())
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise OrcaFileError(path, [Problem(1, t("the file cannot be read ({error})", error=type(exc).__name__),
                                           t("save it as UTF-8 text this user can read"))]) from exc
    return parse(text, path, known)


def is_for(entry: Plugin | Bot, computer: str, roles: set[str]) -> bool:
    """Whether this entry is wanted on this computer."""
    if not entry.computers and not entry.roles:
        return True
    return lists_computer(entry.computers, computer) or bool(roles & set(entry.roles))
