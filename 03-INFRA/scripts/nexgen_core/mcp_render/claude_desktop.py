"""Claude Desktop MCP dialect (`mcpServers` in `claude_desktop_config.json`).

The Electron app, not the CLI: it owns everything else in this file
(preferences, window state), so the renderer only touches the `mcpServers`
table, additively, and re-reads the file just before writing (the app may
save preferences at any moment; a blind overwrite would lose them, and a
write the app later supersedes heals on the next guard cycle).

Default deny: a server is rendered here only when its manifest entry sets
`desktop_allow: true` AND `readonly: true`, or when it sets the explicit
`desktop_allow: write`. One `true` flag is not enough: the Desktop app has no
guardrail hooks, so it is the least protected runtime, and handing it the full
CLI toolset (Vault writes, workflow mutation, arbitrary browser code) would
leave only the "Allow" popup between an untrusted document and the host. A
server that writes is refused unless the owner says `write`, and the refusal
names both ways out and the entry in the log. Revocation is
tracked in a sidecar file: names the renderer wrote that lose the flag
are removed again, while entries the renderer never wrote stay additive
and `check_desktop_allowlist` reports the manifest-known ones instead of
removing them.

An allowlisted remote server is mounted through the engine's HTTP bridge,
the same one Antigravity uses, because the app can only start a child
process: the generated entry holds the URL and the NAME of the bearer
variable, never its value.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import shutil
from pathlib import Path
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.mcp_placement import GATEWAY
from nexgen_core.mcp_render import http_bridge_entry, load_json_object, merge_entry, write_json_config
from nexgen_core.paths import claude_desktop_config
from nexgen_core.processes import windows_command_argv
from nexgen_core.spaces import node as spaces_node

logger = logging.getLogger("nexgen.render.desktop")

#: The manifest flag that opts a server into the Desktop app. Absent or
#: not `true`/`write` means deny, whatever the server's `targets` say.
DESKTOP_ALLOW_KEY = "desktop_allow"

#: The explicit opt-in for a server that writes: the owner accepts it on a
#: runtime with no guardrail hooks (vault-library's hash-checked notes are
#: the case it exists for). It is a declaration, not a guess that the server
#: is read-only.
DESKTOP_ALLOW_WRITE = "write"

#: The declarative counterpart `desktop_allow: true` requires: `mcp add
#: --readonly` writes it, and the renderer refuses a bare `true` without it.
#: The flag says who wants the server on Desktop; this one says the server
#: cannot change anything once it is there, which is the only thing the app
#: can promise. `desktop_allow: write` is the explicit exception.
DESKTOP_READONLY_KEY = "readonly"

#: The per-server keys this renderer writes. Anything else in an entry belongs to
#: the app (a `disabled` toggle set from its screen, for instance) and is kept.
_OWNED_KEYS = frozenset({"command", "args", "env", "url", "type", "headers"})


def _managed_path(cfg_file: Path) -> Path:
    """Sidecar tracking the server names this renderer wrote, so revoking
    the flag removes exactly those and never a hand-added entry."""
    return cfg_file.with_suffix(".managed.json")


def _read_managed(cfg_file: Path) -> set[str]:
    try:
        data = json.loads(_managed_path(cfg_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    names = data.get("mcpServers") if isinstance(data, dict) else None
    return set(names) if isinstance(names, list) and all(isinstance(n, str) for n in names) else set()


def _desktop_allowed(srv: dict) -> bool:
    """Whether a manifest entry may mount on the Desktop app.

    `desktop_allow: true` is a wish and still needs `readonly: true`, the only
    thing that makes the wish safe on a runtime without guardrail hooks.
    `desktop_allow: write` is the owner's explicit decision that this server
    writes and belongs in the app anyway.
    """
    allow = srv.get(DESKTOP_ALLOW_KEY)
    if allow == DESKTOP_ALLOW_WRITE:
        return True
    return allow is True and srv.get(DESKTOP_READONLY_KEY) is True


def allowed_desktop_servers(renderer: Any) -> dict[str, dict]:
    """Resolved manifest entries explicitly allowed on the Desktop app.

    Resolution is the shared one (`McpRenderer._resolve_entry`), so what
    Desktop launches is expanded exactly like what a CLI would launch for
    the same entry. Placement (`targets`, `exposure`) does not apply here:
    the allowlist value is the only gate, which is why it defaults to deny.
    A remote entry is emitted too: it is mounted through the engine's
    `mcp-http-bridge.mjs`, the same way Antigravity mounts one, because the
    app can only be handed a child process. The gateway itself is refused
    even when flagged: behind it sit every lazy server, mutating ones
    included.
    """
    from nexgen_core.config import load_mcp_manifest

    raw: dict = {}
    if renderer.manifest_path.is_file():
        raw = spaces_node.effective(load_mcp_manifest(renderer.manifest_path).get("servers", {}) or {}, renderer.manifest_path)
    allowed: dict[str, dict] = {}
    for name, srv in raw.items():
        if not isinstance(srv, dict) or srv.get("enabled") is False:
            continue
        allow = srv.get(DESKTOP_ALLOW_KEY)
        if allow is None:
            continue
        if not _desktop_allowed(srv):
            if allow is True:
                logger.error(
                    "MCP server %r carries desktop_allow without readonly: add 'readonly: true' "
                    "if it cannot write, or 'desktop_allow: write' if it must; skipped", name,
                )
            else:
                logger.warning(
                    "MCP server %r carries an unsupported desktop_allow value %r: accepted values "
                    "are 'desktop_allow: true' with 'readonly: true' and 'desktop_allow: write'; skipped",
                    name, allow,
                )
            continue
        if name == GATEWAY:
            logger.error(
                "MCP server %r carries desktop_allow: the gateway must never mount on Desktop; skipped", name
            )
            continue
        entry = renderer._resolve_entry(name, srv, "claude-desktop", raw.get(GATEWAY))
        if entry is None:
            continue
        allowed[name] = entry
    return allowed


def gated_desktop_names(renderer) -> set[str]:
    """Allowlisted servers whose `require_env` is unset in this process.

    The recurring guard runs without the shell environment: these resolve
    from an interactive apply and not from the guard, so the guard must
    leave their entries alone instead of deleting what the shell wrote.
    """
    from nexgen_core.config import load_mcp_manifest

    if not renderer.manifest_path.is_file():
        return set()
    raw = spaces_node.effective(load_mcp_manifest(renderer.manifest_path).get("servers", {}) or {}, renderer.manifest_path)
    return {
        name for name, srv in raw.items()
        if isinstance(srv, dict) and srv.get("enabled") is not False
        and _desktop_allowed(srv) and name != GATEWAY
        and srv.get("require_env") and not renderer.has_env(srv["require_env"])
    } - set(renderer.retired_server_names())


def _names_command(path: str, command: str, windows: bool | None = None) -> bool:
    """True when `path` is an executable called `command`.

    Windows matches case-insensitively and through PATHEXT, which is how
    `shutil.which` found it (it answers `tool.EXE` for `tool`).
    """
    name = Path(path).name
    if not (os.name == "nt" if windows is None else windows):
        return name == command
    exts = [e.lower() for e in os.environ.get("PATHEXT", ".EXE;.CMD;.BAT;.COM").split(";") if e]
    stem, suffix = os.path.splitext(name.lower())
    return name.lower() == command.lower() or (stem == command.lower() and suffix in exts)


def _absolute_command(command: str, previous: str = "") -> str:
    """Bare commands depend on the launcher's PATH, and the app starts
    from the graphical session with a minimal one (macOS especially).
    Resolve what the renderer can see; keep the bare name (with a
    warning) when it cannot, instead of writing an entry known dead.

    A path written earlier for the same command wins while it still
    exists: the guard and an interactive shell see different PATHs, and
    re-resolving each time made them rewrite the entry against each other.
    """
    if not command or "/" in command or "\\" in command:
        return command
    if previous and _names_command(previous, command) and os.access(previous, os.X_OK):
        return previous
    found = shutil.which(command)
    return found or command


def _desktop_argv(command: str, args: list[Any]) -> list[str]:
    """The argv the app should start for `command`, with the engine's Windows shim rule applied.

    Desktop spawns `command` itself, with no command interpreter of its
    own: an npm batch shim written as an absolute path under `Program
    Files` dies at the space in it there, exactly as it did for every
    other launcher in the engine. `windows_command_argv` is that one rule
    (and the identity on POSIX), so an npm shim becomes node and its entry
    here too instead of a second copy of the fix. Non-Windows behaviour is
    unchanged because the rule itself passes the argv through there.
    """
    return windows_command_argv([command, *args])


def _render_server_entries(renderer, servers, mcp_servers) -> None:
    """Merge managed server entries while keeping existing fields."""
    for name, srv in servers.items():
        if srv.get("transport") == "http" or srv.get("url"):
            # A remote server reaches the app the way it reaches Antigravity:
            # the shared bridge, the URL, and the NAME of the bearer variable.
            # The value stays in the app's own environment, never in this file.
            entry = http_bridge_entry(renderer, srv)
        else:
            entry = {
                "command": srv.get("command", ""),
                "args": srv.get("args", []),
                "env": srv.get("env", {}),
            }
        raw_command = entry.get("command", "")
        previous = mcp_servers.get(name, {}).get("command", "") if isinstance(mcp_servers.get(name), dict) else ""
        command = _absolute_command(raw_command, previous)
        if command == raw_command and raw_command and "/" not in raw_command and "\\" not in raw_command:
            logger.warning("MCP server %r: command %r not on PATH, writing it bare for Desktop", name, raw_command)
        launch = _desktop_argv(command, entry.get("args", []))
        mcp_servers[name] = merge_entry(mcp_servers.get(name), {
            "command": launch[0],
            "args": launch[1:],
            "env": entry.get("env", {}),
        }, _OWNED_KEYS)



def _render_impl(renderer, write: bool = False) -> tuple[bool, str]:
    servers = allowed_desktop_servers(renderer)
    cfg_file = claude_desktop_config(renderer.home)
    existing = load_json_object(cfg_file)
    before = copy.deepcopy(existing)

    if not cfg_file.is_file() and not cfg_file.parent.is_dir():
        # No app directory: no evidence the app ever launched here (a
        # headless machine, for example). Creating the file would only
        # get in the way of first-launch defaults.
        return True, t("Claude Desktop configuration updated")

    mcp_servers = existing.get("mcpServers", {})
    if not isinstance(mcp_servers, dict):
        raise ValueError(f"Could not render {cfg_file}: mcpServers must be an object")
    for retired in renderer.retired_server_names():
        mcp_servers.pop(retired, None)
    gated = gated_desktop_names(renderer) & set(mcp_servers)
    for stale in _read_managed(cfg_file) - set(servers) - gated:
        mcp_servers.pop(stale, None)
    _render_server_entries(renderer, servers, mcp_servers)

    if mcp_servers or "mcpServers" in existing:
        existing["mcpServers"] = mcp_servers
    if not cfg_file.is_file() and "mcpServers" not in existing:
        # Never launched and nothing to say: the app also owns
        # first-launch defaults in this file, so a bare managed file
        # would only get in their way.
        return True, t("Claude Desktop configuration updated")
    sidecar = _managed_path(cfg_file)
    try:
        sidecar_before = sidecar.read_text(encoding="utf-8")
    except OSError:
        sidecar_before = None
    sidecar_text = json.dumps({"mcpServers": sorted(set(servers) | gated)}, indent=2) + "\n"
    if write:
        if cfg_file.is_file() and not renderer.previewing:
            # The app saves preferences and window state into this same file at
            # any moment, and one of those saves can land between the read above
            # and this write: read the file as it is now and re-apply only
            # `mcpServers`, the one table this render owns, so nothing the app
            # saved in between is lost. The re-read sits after the table is
            # computed on purpose: any earlier and the save it protects against
            # still has the whole computation to land in.
            fresh = load_json_object(cfg_file)
            freshly_read = copy.deepcopy(fresh)
            if mcp_servers or "mcpServers" in fresh:
                fresh["mcpServers"] = mcp_servers
            write_json_config(renderer, cfg_file, freshly_read, fresh)
        else:
            write_json_config(renderer, cfg_file, before, existing)
        if sidecar_text != sidecar_before:
            renderer._backup_and_write(sidecar, sidecar_text)
    return True, t("Claude Desktop configuration updated")


def render(renderer, write: bool = False) -> tuple[bool, str]:
    """Generates the Desktop app's `mcpServers` table, nothing else."""
    return _render_impl(renderer, write)
