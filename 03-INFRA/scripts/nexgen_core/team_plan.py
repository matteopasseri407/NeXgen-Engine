"""What the team would look like on this machine, and the command that proposes each bot.

nexgen: one-job reason="compare the declared roles with this machine and with Orca, and build the exact `orca bot create --offer` command for each missing bot"
One job: from the role files, this machine's recorded role, the vault and Orca's
list of bots, say per role where it belongs, whether Orca already has its bot,
what this machine lacks for it, and how to propose it.

It only reads, and talks to Orca only with its public commands. The engine never
creates a bot: `offer_command` builds the card the person accepts or declines.
A bot is recognised by a stable marker the proposal puts first in its purpose
(`[nexgen-role:<id>]`, with `@<computer>` for a role every machine has): Orca
shortens the purpose it lists, so the marker has to be at the start. A bot made
before NeXgen counts when a person adopted it for the role (`team_adopted`).
"""
from __future__ import annotations

import socket
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import roles as machine_roles
from nexgen_core import team_adopted
from nexgen_core.checks.orca_checks import _VERSION_RE, _binary, _json, _run
from nexgen_core.config import load_mcp_manifest, load_skills_manifest
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, skills_manifest
from nexgen_core.team_roles import Role

#: What every proposed bot is told about how to answer, for `orca bot create --reports`.
REPORTS = "One line with the answer first, then at most five short lines. No wide tables, no pasted JSON."


@dataclass(frozen=True)
class OrcaState:
    """What Orca says: `binary` is None when it is not installed, `bots` is None when it did not answer."""

    binary: str | None
    version: str | None
    bots: list[dict] | None
    panel_binary: str | None = None


def read_orca() -> OrcaState:
    """The bot service and installed desktop app, each queried through its own public CLI."""
    binary = _binary()
    app = _desktop_binary()
    binary = binary or app
    panel_binary = app or (binary if not sys.platform.startswith("linux") else None)
    candidates = list(dict.fromkeys(candidate for candidate in (app, binary) if candidate))
    match = None
    for candidate in candidates:
        done = _run(candidate, "--version")
        match = _VERSION_RE.match(done.stdout or "") if done is not None and done.returncode == 0 else None
        if match:
            break
    if binary is None or match is None:
        return OrcaState(None, None, None, panel_binary)
    result = _json(binary, "bot", "list", "--json")
    bots = result.get("bots") if result else None
    return OrcaState(binary, match.group(1), [b for b in bots if isinstance(b, dict)] if isinstance(bots, list) else None,
                     panel_binary)


def _desktop_binary() -> str | None:
    """An installed Orca Desktop CLI, independent of the headless service override and display session."""
    if sys.platform.startswith("linux"):
        return shutil.which("orca-ide")
    found = shutil.which("orca")
    if found:
        return found
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        candidate = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "orca" / "resources" / "bin" / "orca.exe"
        return str(candidate) if candidate.is_file() else None
    return None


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
    return bool(_matching_bot(role, state, host, wanted))


def _matching_bot(role: Role, state: OrcaState, host: str, wanted: str | None = None) -> dict | None:
    """One unambiguous existing bot, matched only by declared role, NeXgen marker or exact role name."""
    if state.bots is None:
        return None
    marker_text = wanted or marker(role, host)
    names = {role.name.casefold(), bot_name(role, host).casefold()}
    matches = []
    for bot in bots_here(state.bots):
        role_values = bot.get("roles", bot.get("role", bot.get("nexgenRole", bot.get("nexgen_role", []))))
        role_values = role_values if isinstance(role_values, list) else [role_values]
        text = " ".join(str(bot.get(key) or "") for key in ("specialty", "purpose", "name", "role", "roles"))
        normalized = " ".join(text.split()).casefold()
        purpose = " ".join(role.purpose.split()).casefold()
        marked = marker_text in text
        declared = any(str(value).casefold() in {role.id.casefold(), role.name.casefold()} for value in role_values)
        named = str(bot.get("name") or "").casefold() in names
        described = bool(purpose and purpose in normalized)
        if marked or declared or named or described:
            matches.append(bot)
    return matches[0] if len(matches) == 1 else None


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
    return {"skills": [s for s in role.skills if s not in have["skills"]],
            "mcp": [m for m in role.mcp if m not in have["mcp"]],
            "spaces": [s for s in spaces if not (vault_data / s).exists()]}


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
        candidate = None if bot else _matching_bot(r, state, host)
        entries.append({"id": r.id, "name": r.name, "pack": r.pack, "tier": r.tier, "lives": r.lives,
                        "placement": placement(r, machine_role), "exists": True if bot else _exists(r, state, host),
                        "adopted": bot, "candidate": candidate,
                        "missing": _missing(r, have, vault_data), "proposal": proposal(r, host)})
    return entries
