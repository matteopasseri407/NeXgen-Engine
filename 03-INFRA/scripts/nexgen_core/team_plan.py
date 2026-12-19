"""What the team would look like on this machine, and the command that proposes each bot.

nexgen: one-job reason="compare the declared roles with this machine and with Orca, and build the exact `orca bot create --offer` command for each missing bot"
One job: from the role files, this machine's recorded role, the vault and Orca's
list of bots, say per role where it belongs, whether Orca already has its bot,
what this machine lacks for it, and how to propose it.

It only reads, and talks to Orca only with its public commands. The engine never
creates a bot: `offer_command` builds the card the person accepts or declines.
Bots are recognised by the stable marker the proposal puts first in its purpose
(`[nexgen-role:<id>]`, with `@<computer>` for a role every machine has), a recorded
adoption, or one unambiguous role clue in their name or instructions. Ambiguous
clues are listed for the person, never sent to a create offer.
"""
from __future__ import annotations

import socket
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import roles as machine_roles
from nexgen_core import team_adopted
from nexgen_core.checks.orca_checks import _VERSION_RE, _binary, _json, _run
from nexgen_core.config import load_mcp_manifest, load_skills_manifest
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, resolve_home, skills_manifest
from nexgen_core.team_roles import Role

#: What every proposed bot is told about how to answer, for `orca bot create --reports`.
REPORTS = "One line with the answer first, then at most five short lines. No wide tables, no pasted JSON."
BUILTIN_PACKS = frozenset({"core", "automations", "mail", "council", "local"})


@dataclass(frozen=True)
class OrcaState:
    """What Orca says: `binary` is None when it is not installed, `bots` is None when it did not answer."""

    binary: str | None
    version: str | None
    bots: list[dict] | None
    panel_binary: str | None = None
    panel_plugins: list[dict] | None = None
    version_source: str | None = None


def _version(binary: str | None) -> str | None:
    if not binary:
        return None
    done = _run(binary, "--version")
    match = _VERSION_RE.match(done.stdout or "") if done is not None and done.returncode == 0 else None
    return match.group(1) if match else None


def _version_source(binary: str | None) -> str | None:
    """Describe the selected CLI's context without probing another Orca installation."""
    if not binary:
        return None
    default_config = str(resolve_home() / ".config")
    if (os.environ.get("ORCA_CLI_COMMAND") or os.environ.get("ORCA_USER_DATA_PATH")
            or (os.environ.get("XDG_CONFIG_HOME") and os.environ["XDG_CONFIG_HOME"] != default_config)):
        return t("Orca without a window")
    if sys.platform == "win32" or sys.platform == "darwin" or Path(binary).name.casefold() == "orca-ide":
        return t("Orca Desktop")
    return t("Orca CLI")


def read_orca(*, include_panel: bool = False) -> OrcaState:
    """The Orca this command reaches; bots, automations, version and panel share that one source."""
    binary = _binary()
    version = _version(binary)
    version_source = _version_source(binary)
    if binary is None or version is None:
        return OrcaState(None, None, None, binary, None, version_source)
    result = _json(binary, "bot", "list", "--json")
    bots = result.get("bots") if result else None
    panel_result = _json(binary, "plugin", "list", "--json") if include_panel else None
    plugins = panel_result.get("plugins") if panel_result else None
    panel_plugins = [p for p in plugins if isinstance(p, dict)] if isinstance(plugins, list) else None
    return OrcaState(binary, version, [b for b in bots if isinstance(b, dict)] if isinstance(bots, list) else None,
                     binary if include_panel else None, panel_plugins, version_source)


#: Keys of a listed bot that say it lives on another computer.
ELSEWHERE_KEYS = ("server", "client", "computer", "onClient", "on")


def bots_here(bots: list[dict]) -> list[dict]:
    """The listed bots that live on this computer: Orca lists those of paired computers beside them."""
    return [bot for bot in bots if not any(bot.get(key) for key in ELSEWHERE_KEYS)]


def marker(role: Role, host: str) -> str:
    """The text that tells a bot's purpose which role it was proposed for."""
    suffix = f"@{host}" if role.lives == "every-machine" else ""
    return f"[nexgen-role:{role.id}{suffix}]"


def bot_name(role: Role, host: str) -> str:
    return f"{role.name} {host}" if role.lives == "every-machine" else role.name


def placement(role: Role, machine_role: str | None) -> str:
    """`here`, `elsewhere` (it belongs on the server) or `unknown` (this machine never said what it is)."""
    if role.lives != "server":
        return "here"
    if machine_role is None:
        return "unknown"
    return "here" if machine_role == machine_roles.SERVER_ROLE else "elsewhere"


def _exists(role: Role, state: OrcaState, host: str) -> bool | None:
    if state.bots is None:
        return None
    wanted = marker(role, host)
    marked = any(wanted in " ".join(str(bot.get(key) or "") for key in (
        "specialty", "purpose", "name", "role", "roles", "instructions", "does", "description"))
                 for bot in bots_here(state.bots))
    return marked


def _matching_bots(role: Role, state: OrcaState, host: str) -> list[dict]:
    """Existing bots that clearly or plausibly do the role, for explicit adoption or person selection."""
    if state.bots is None:
        return []
    marker_text = marker(role, host)
    names = {role.name.casefold(), bot_name(role, host).casefold()}
    matches = []
    for bot in bots_here(state.bots):
        role_values = bot.get("roles", bot.get("role", bot.get("nexgenRole", bot.get("nexgen_role", []))))
        role_values = role_values if isinstance(role_values, list) else [role_values]
        text = " ".join(str(bot.get(key) or "") for key in (
            "specialty", "purpose", "name", "role", "roles", "instructions", "instruction", "does",
            "systemPrompt", "system_prompt", "description", "skills", "prompt"))
        normalized = " ".join(text.split()).casefold()
        purpose = " ".join(role.purpose.split()).casefold()
        marked = marker_text in text
        declared = any(str(value).casefold() in {role.id.casefold(), role.name.casefold()} for value in role_values)
        named = str(bot.get("name") or "").casefold() in names
        described = bool(purpose and purpose in normalized)
        relevant = any(term in normalized for term in _role_terms(role, host))
        if marked or declared or named or described or relevant:
            matches.append(bot)
    return matches


def _role_terms(role: Role, host: str) -> tuple[str, ...]:
    """Useful role clues for the unmarked bots people already use on their computers."""
    if role.id == "machine":
        return tuple(term for term in ("machine", "macchina", "computer", "nexgen-machine-manager", host.casefold())
                     if term)
    if role.id == "developer":
        return ("developer", "sviluppatore", "coding", "code work", "repository", "nexgen-discipline")
    return (role.id.casefold(), role.name.casefold())


def _have(vault_data: Path) -> dict[str, set[str]]:
    """The skills and MCP servers this machine's manifests declare."""
    def names(path: Path, loader, key: str) -> set[str]:
        try:
            return set(loader(path).get(key, {})) if path.is_file() else set()
        except Exception:  # nexgen: allow reason="an unreadable manifest is reported by the doctor; here it only means every name counts as missing"
            return set()

    return {"skills": names(skills_manifest(vault_data), load_skills_manifest, "skills"),
            "mcp": names(mcp_manifest(vault_data), load_mcp_manifest, "servers")}


def _missing(role: Role, have: dict[str, set[str]], vault_data: Path) -> dict[str, list[str]]:
    """Declared skills, MCP servers and Vault spaces this machine does not have."""
    spaces = dict.fromkeys((*role.spaces_read, *role.spaces_write))
    missing = {"skills": [s for s in role.skills if s not in have["skills"]],
               "mcp": [m for m in role.mcp if m not in have["mcp"]],
               "spaces": [s for s in spaces if not (vault_data / s).exists()]}
    # External packs own their skills/MCP in the product plugin, not in NeXgen manifests.
    if role.pack not in BUILTIN_PACKS:
        missing["skills"] = []
        missing["mcp"] = []
    return missing


def proposal(role: Role, host: str) -> dict[str, str]:
    """The name, purpose and instructions the card carries; the purpose starts with the marker."""
    does = " ".join(role.soul.split())
    does += f" Skills: {', '.join(role.skills)}." if role.skills else ""
    does += f" MCP servers: {', '.join(role.mcp)}." if role.mcp else ""
    does += f" Vault spaces: read {', '.join(role.spaces_read) or 'none'}; write {', '.join(role.spaces_write) or 'none'}."
    return {"name": bot_name(role, host), "purpose": f"{marker(role, host)} {role.purpose}", "does": does}


def offer_command(role: Role, host: str) -> list[str]:
    """The exact command that proposes this role's bot. Nothing is created until the person presses Create."""
    p = proposal(role, host)
    return ["orca", "bot", "create", "--offer", "--name", p["name"], "--purpose", p["purpose"],
            "--does", p["does"], "--reports", REPORTS, "--json"]


def select_roles(all_roles: list[Role], packs: list[str], role_ids: list[str] | None = None) -> list[Role]:
    """The core roles plus the named packs, or exactly the named roles. ValueError names what does not exist."""
    known_packs = sorted({r.pack for r in all_roles} - {"core"})
    unknown_packs = [p for p in packs if p not in known_packs]
    if unknown_packs:
        raise ValueError(t("Unknown pack {packs}. Packs: {known}", packs=", ".join(unknown_packs), known=", ".join(known_packs)))
    if role_ids:
        unknown = [r for r in role_ids if r not in {x.id for x in all_roles}]
        if unknown:
            raise ValueError(t("Unknown role {roles}. Roles: {known}", roles=", ".join(unknown),
                               known=", ".join(x.id for x in all_roles)))
        return [r for r in all_roles if r.id in role_ids]
    return [r for r in all_roles if r.pack == "core" or r.pack in packs]


def build_plan(selected: list[Role], state: OrcaState, vault_data: Path, host: str | None = None) -> list[dict]:
    """One entry per role: placement, whether its bot exists (proposed or adopted), what is missing and the proposal."""
    host = host or socket.gethostname()
    machine_role = machine_roles.declared_role(vault_root=vault_data)
    have = _have(vault_data)
    adopted = team_adopted.load()
    entries = []
    for r in selected:
        bot = team_adopted.covering(adopted.get(r.id), state.bots)
        candidates = [] if bot else _matching_bots(r, state, host)
        candidate = candidates[0] if len(candidates) == 1 else None
        entries.append({"id": r.id, "name": r.name, "pack": r.pack, "tier": r.tier, "lives": r.lives,
                        "placement": placement(r, machine_role), "exists": True if bot else _exists(r, state, host),
                        "adopted": bot, "candidate": candidate, "candidates": candidates,
                        "missing": _missing(r, have, vault_data), "proposal": proposal(r, host)})
    return entries
