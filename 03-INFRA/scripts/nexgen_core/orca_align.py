"""How this computer's Orca differs from `orca.yaml`, and who can close each difference.

nexgen: one-job reason="compare what orca.yaml wants on this computer with what Orca lists, for the plan, sync and the doctor"
One job: read Orca with its public commands (`plugin list`, `bot list`) and return one `Difference` per plugin or
bot that is missing, extra or not as declared. Nothing here writes.

`who` says who can close it: `engine` (`orca apply` runs the command, and Orca itself stops when a plugin that
runs code needs approval), `bot` (an offer card, which Orca accepts from a bot's chat only) or `person`. The
engine never carries an approval fingerprint and never removes anything.
"""
from __future__ import annotations

import json
import re
import shlex
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import orca_wanted, team_plan
from nexgen_core.checks.orca_checks import _json
from nexgen_core.config import ConfigError
from nexgen_core.i18n import t
from nexgen_core.orca_plan import PLUGIN_DIRNAME, PLUGIN_MANIFEST, _plugin_id
from nexgen_core.orca_wanted import Bot, Plugin, Wanted
from nexgen_core.paths import resolve_engine_root
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.spaces import node

#: Keys of a listed bot that say it lives on another computer.
_ELSEWHERE = ("server", "client", "computer")
_TEAM_MARKER = "[nexgen-role:"  #: bots of `nexgen team`, which that command manages


@dataclass(frozen=True)
class Difference:
    kind: str  #: `plugin` or `bot`
    id: str
    state: str  #: `missing`, `extra`, `version`, `disabled`, `broken` or `agent`
    who: str  #: `engine`, `bot` or `person`
    argv: tuple[str, ...] = ()
    note: str = ""

    def to_dict(self) -> dict:
        return {"kind": self.kind, "id": self.id, "state": self.state, "who": self.who,
                "command": shlex.join(self.argv) if self.argv else "", "note": self.note}


@dataclass(frozen=True)
class Alignment:
    computer: str
    roles: tuple[str, ...]
    orca: str  #: `ok`, `absent` or `silent` (installed, but it did not answer)
    binary: str | None
    differences: tuple[Difference, ...] = ()

    def to_dict(self) -> dict:
        return {"computer": self.computer, "roles": list(self.roles), "orca": self.orca,
                "aligned": not self.differences if self.orca == "ok" else None,
                "differences": [d.to_dict() for d in self.differences]}


def _engine_panel() -> Path:
    return resolve_engine_root().parent / PLUGIN_DIRNAME


def _is_folder(source: str) -> bool:
    return source.startswith(("/", ".", "~")) or bool(re.match(r"[A-Za-z]:[\\/]", source))


def _install(plugin: Plugin) -> tuple[str, ...]:
    """The `orca plugin install` that brings this plugin, at its version when the source can be pinned."""
    source = _engine_panel().as_posix() if plugin.source == "engine" else plugin.source
    command = ("orca", "plugin", "install", source)
    pinnable = "/" in source and not _is_folder(source) and "#" not in source and "@" not in source.rsplit("/", 1)[-1]
    return (*command, "--ref", f"v{plugin.version}") if plugin.version and pinnable else command


def _wanted_version(plugin: Plugin) -> str:
    """The declared version; for the engine's own panel, the one its folder carries."""
    if plugin.version or plugin.source != "engine" or _plugin_id(_engine_panel()) is None:
        return plugin.version
    manifest = json.loads((_engine_panel() / PLUGIN_MANIFEST).read_text(encoding="utf-8"))
    return str(manifest.get("version") or "")


def _plugin_difference(plugin: Plugin, have: dict | None) -> Difference | None:
    """What separates one wanted plugin from what Orca lists under its key."""
    key = plugin.key
    if have is None:
        return Difference("plugin", key, "missing", "engine", _install(plugin))
    wanted, installed = _wanted_version(plugin), str(have.get("version") or "")
    if wanted and installed != wanted:
        # A catalog install moves with `update`; a folder or a tag is installed again from the declared source.
        source = plugin.source
        reinstall = source == "engine" or _is_folder(source) or "/" in source
        command = _install(plugin) if reinstall else ("orca", "plugin", "update", key)
        return Difference("plugin", key, "version", "engine", command,
                          t("Here {installed}, wanted {wanted}.", installed=installed or "?", wanted=wanted))
    status = have.get("status")
    if status == "disabled":
        return Difference("plugin", key, "disabled", "engine", ("orca", "plugin", "enable", key))
    if status == "pending" or have.get("needsReconsent") is True:
        return Difference("plugin", key, "disabled", "person", ("orca", "plugin", "enable", key),
                          t("It waits for a person's approval on this computer."))
    if status in ("errored", "invalid"):
        return Difference("plugin", key, "broken", "person", ("orca", "plugin", "logs", key))
    return None


def _plugin_differences(wanted: list[Plugin], listed: list[dict]) -> list[Difference]:
    have = {str(p.get("pluginKey")): p for p in listed}
    found = [d for plugin in wanted if (d := _plugin_difference(plugin, have.get(plugin.key)))]
    keys = {plugin.key for plugin in wanted}
    found += [Difference("plugin", key, "extra", "person", ("orca", "plugin", "uninstall", key),
                         t("Not in orca.yaml for this computer: keep it by adding it there, or remove it."))
              for key, p in have.items() if key not in keys and not p.get("bundled") and not p.get("isDev")]
    return found


def offer_command(bot: Bot) -> tuple[str, ...]:
    """The card that proposes this bot. Orca takes no model or skills as options, so they travel as its work."""
    command = ["orca", "bot", "create", "--offer", "--name", bot.name]
    for flag, value in (("--purpose", bot.purpose), ("--template", bot.template), ("--agent", bot.agent)):
        command += [flag, value] if value else []
    does = [f"Model: {bot.model}." if bot.model else "", f"Skills: {', '.join(bot.skills)}." if bot.skills else ""]
    if any(does):
        command += ["--does", " ".join(filter(None, does))]
    return (*command, "--json")


def _bot_differences(wanted: list[Bot], listed: list[dict]) -> list[Difference]:
    here = {str(b.get("name")).casefold(): b for b in listed if not any(b.get(k) for k in _ELSEWHERE)}
    found = []
    for bot in wanted:
        have = here.get(bot.name.casefold())
        if have is None:
            note = t("Choose the model {model} on the card or in the bot's settings.", model=bot.model) if bot.model else ""
            found.append(Difference("bot", bot.name, "missing", "bot", offer_command(bot), note))
        elif bot.agent and have.get("agent") != bot.agent:
            found.append(Difference("bot", bot.name, "agent", "person", note=t(
                "Here it runs on {installed}, wanted {wanted}: change it in the bot's settings in Orca.",
                installed=have.get("agent") or "?", wanted=bot.agent)))
    names = {bot.name.casefold() for bot in wanted}
    found += [Difference("bot", str(b.get("name")), "extra", "person",
                         note=t("Not in orca.yaml for this computer: keep it by adding it there, or remove it in Orca."))
              for name, b in here.items() if name not in names and _TEAM_MARKER not in str(b.get("specialty"))]
    return found


def compare(wanted: Wanted, vault_data: Path) -> Alignment:
    """This computer against what the file wants on it."""
    computer = node.computer_name()
    roles = orca_wanted.computer_roles(vault_data, computer)
    state = team_plan.read_orca()

    def result(orca: str, differences: tuple[Difference, ...] = ()) -> Alignment:
        return Alignment(computer, tuple(sorted(roles)), orca, state.binary, differences)

    if state.binary is None:
        return result("absent")
    found: list[Difference] = []
    if wanted.plugins is not None:
        reply = _json(state.binary, "plugin", "list", "--json")
        if reply is None or not isinstance(reply.get("plugins"), list):
            return result("silent")
        mine = [p for p in wanted.plugins if orca_wanted.is_for(p, computer, roles)]
        found += _plugin_differences(mine, [p for p in reply["plugins"] if isinstance(p, dict)])
    if wanted.bots is not None:
        if state.bots is None:
            return result("silent")
        found += _bot_differences([b for b in wanted.bots if orca_wanted.is_for(b, computer, roles)], state.bots)
    return result("ok", tuple(found))


def alignment(vault_data: Path) -> Alignment | None:
    """None when the Vault has no `orca.yaml`: Orca is then not even asked. `ConfigError` on a wrong file."""
    wanted = orca_wanted.load(vault_data)
    return None if wanted is None else compare(wanted, vault_data)


def _counts(found: Alignment) -> str:
    states = Counter(d.state for d in found.differences)
    other = len(found.differences) - states["missing"] - states["extra"]
    return t("{missing} missing, {different} different, {extra} extra",
             missing=states["missing"], different=other, extra=states["extra"])


def check_orca_alignment(vault_data: Path) -> CheckOutcome | None:
    """The doctor's one line; nothing to say without the file."""
    def line(severity: Severity, message: str, action: str | None = None) -> CheckOutcome:
        return CheckOutcome(id="orca.alignment", severity=severity, message=message, action=action)

    try:
        found = alignment(vault_data)
    except ConfigError as exc:
        return line(Severity.WARN, t("orca.yaml cannot be used: {error}", error=exc),
                    t("Fix the line named above, then run 'nexgen orca plan'."))
    if found is None:
        return None
    if found.orca == "absent":
        return line(Severity.OK, t("Orca is not installed here, so orca.yaml has nothing to align."))
    if found.orca == "silent":
        return line(Severity.WARN, t("Orca did not answer, so its alignment with orca.yaml is unknown."),
                    t("Start Orca once, then run 'nexgen doctor' again."))
    if not found.differences:
        return line(Severity.OK, t("Orca's plugins and bots here match orca.yaml."))
    return line(Severity.WARN, t("Orca on this computer differs from orca.yaml: {counts}.", counts=_counts(found)),
                t("Run 'nexgen orca plan' to see each one, then 'nexgen orca apply'."))


def sync_line(vault_data: Path) -> str | None:
    """The one line `nexgen sync` adds when this computer is not aligned; None otherwise."""
    outcome = check_orca_alignment(vault_data)
    if outcome is None or outcome.severity is Severity.OK:
        return None
    return f"{outcome.message} {outcome.action}"
