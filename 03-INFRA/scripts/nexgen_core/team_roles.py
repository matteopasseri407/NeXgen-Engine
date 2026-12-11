"""The roles of the neutral bot team, read from their YAML files.

nexgen: one-job reason="read and validate the role files, so every command that proposes the team starts from the same checked data"
One job: turn `team/team.yaml` and `team/roles/*.yaml` into `Role` objects, or
say precisely which file and field is wrong.

A role is data, not code: the same files describe the team to `nexgen team plan`,
`nexgen team offer` and `nexgen orca plan`. A tier is a band (`frontier`,
`standard`, `light`, `local`), never a vendor or a model, so the files stay neutral.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from nexgen_core.i18n import t

LIVES = ("server", "every-machine", "any")
TIERS = ("frontier", "standard", "light", "local")
_TEXT_FIELDS = ("id", "name", "purpose", "soul", "pack")


class TeamError(Exception):
    """The role files are not valid; `problems` names each file and field."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Automation:
    name: str
    when: str  #: a cron expression, as `orca automations create --trigger` takes it
    asks: str
    precheck: str = ""  #: a command with no model: the run starts only when it exits 0
    lightest: bool = False  #: run it on the cheapest model the bot's agent offers
    reserve: bool = False  #: propose a twin on the tier's reserve model, for when the plan is out
    sensitive: bool = False  #: sensitive data: no twin, no other model, skipped when the plan is out


@dataclass(frozen=True)
class Role:
    id: str
    name: str
    purpose: str
    lives: str
    tier: str
    soul: str
    skills: tuple[str, ...]
    mcp: tuple[str, ...]
    spaces_read: tuple[str, ...]
    spaces_write: tuple[str, ...]
    automations: tuple[Automation, ...]
    pack: str


def team_dir(engine_root: Path) -> Path:
    """Where the installed engine ships the team files."""
    return Path(engine_root) / "agent-universal-layer" / "team"


def load_common(team: Path) -> str:
    """The text every bot shares (`team/common.yaml`), added after each role's own soul; `TeamError` when unreadable."""
    try:
        raw = yaml.safe_load((team / "common.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise TeamError([t("common.yaml: cannot be read ({reason})", reason=str(exc).splitlines()[0])]) from exc
    soul = raw.get("soul") if isinstance(raw, dict) else None
    if not isinstance(soul, str) or not soul.strip():
        raise TeamError([t("common.yaml: 'soul' must be the text every bot shares")])
    return soul.strip()


def _names(raw: dict, key: str, where: str, problems: list[str]) -> tuple[str, ...]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        problems.append(t("{where}: '{key}' must be a list of names", where=where, key=key))
        return ()
    return tuple(value)


def _automations(raw: dict, where: str, problems: list[str]) -> tuple[Automation, ...]:
    found = []
    for item in raw.get("automations") or []:
        item = item if isinstance(item, dict) else {}
        name = str(item.get("name") or "")
        if not (name and item.get("when") and item.get("asks")):
            problems.append(t("{where}: automation '{name}' needs 'when' and 'asks'", where=where, name=name))
            continue
        if item.get("model") not in (None, "lightest"):  # a band, never a model's name
            problems.append(t("{where}: {key} '{value}' is not one of {allowed}",
                              where=where, key="model", value=item["model"], allowed="lightest"))
            continue
        flags = {key: item.get(key, False) for key in ("reserve", "sensitive")}
        wrong = next((key for key, value in flags.items() if not isinstance(value, bool)), None)
        if wrong or all(flags.values()):  # sensitive data never goes to a reserve
            key = wrong or "reserve"
            problems.append(t("{where}: {key} '{value}' is not one of {allowed}", where=where, key=key,
                              value=item[key], allowed="false" if not wrong else "true, false"))
            continue
        found.append(Automation(**flags, name=name, when=str(item["when"]), asks=str(item["asks"]).strip(),
                                precheck=str(item.get("precheck") or "").strip(),
                                lightest=item.get("model") == "lightest"))
    return tuple(found)


def _parse_role(path: Path, problems: list[str]) -> Role | None:
    """One role file, or None after recording what is wrong with it."""
    where = path.name
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        problems.append(t("{where}: not valid YAML ({reason})", where=where, reason=str(exc).splitlines()[0]))
        return None
    if not isinstance(raw, dict):
        problems.append(t("{where}: not valid YAML (a role is a mapping)", where=where))
        return None
    before = len(problems)
    for key in _TEXT_FIELDS:
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            problems.append(t("{where}: missing '{key}'", where=where, key=key))
    if raw.get("id") and raw["id"] != path.stem:
        problems.append(t("{where}: id '{id}' must match the file name", where=where, id=raw["id"]))
    for key, allowed in (("lives", LIVES), ("tier", TIERS)):
        if raw.get(key) not in allowed:
            problems.append(t("{where}: {key} '{value}' is not one of {allowed}",
                              where=where, key=key, value=raw.get(key), allowed=", ".join(allowed)))
    spaces = raw.get("spaces") if isinstance(raw.get("spaces"), dict) else {}
    skills, mcp = _names(raw, "skills", where, problems), _names(raw, "mcp", where, problems)
    read, write = _names(spaces, "read", where, problems), _names(spaces, "write", where, problems)
    automations = _automations(raw, where, problems)
    if len(problems) > before:
        return None
    return Role(id=raw["id"], name=raw["name"], purpose=" ".join(raw["purpose"].split()), lives=raw["lives"],
                tier=raw["tier"], soul=raw["soul"].strip(), skills=skills, mcp=mcp,
                spaces_read=read, spaces_write=write, automations=automations, pack=raw["pack"])


def load_team(team: Path) -> list[Role]:
    """Every role `team.yaml` lists, in its order; `TeamError` when any file is wrong."""
    problems: list[str] = []
    try:
        listed = (yaml.safe_load((team / "team.yaml").read_text(encoding="utf-8")) or {}).get("roles")
    except (OSError, yaml.YAMLError, AttributeError) as exc:
        raise TeamError([t("team.yaml: cannot be read ({reason})", reason=str(exc).splitlines()[0])]) from exc
    if not isinstance(listed, list) or not all(isinstance(i, str) for i in listed):
        raise TeamError([t("team.yaml: 'roles' must be a list of role ids")])
    try:
        common = load_common(team)
    except TeamError as exc:
        problems.extend(exc.problems)
        common = ""
    roles: list[Role] = []
    for role_id in listed:
        path = team / "roles" / f"{role_id}.yaml"
        if not path.is_file():
            problems.append(t("team.yaml lists '{id}' but roles/{id}.yaml does not exist", id=role_id))
            continue
        role = _parse_role(path, problems)
        if role is not None:
            roles.append(replace(role, soul=f"{role.soul}\n{common}"))
    for path in sorted((team / "roles").glob("*.yaml")):
        if path.stem not in listed:
            problems.append(t("roles/{id}.yaml is not listed in team.yaml", id=path.stem))
    if problems:
        raise TeamError(problems)
    return roles
