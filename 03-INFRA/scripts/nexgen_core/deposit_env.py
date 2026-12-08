"""The credentials this machine's secrets deposit materialized: `~/.config/nexgen/secrets.env` (`export K='v'`).

systemd cannot load that file (`export` is not an assignment it accepts), so the commands the
timers launch read it here, at their entry point, and put the missing keys into their own
environment. A token that is safely in the deposit therefore reaches a CLI started from a
launcher: "Supabase / Vercel are not found" is what it looked like before. Whoever reads it for a
server's credential (the gateway when it starts the server, the doctor when it asks whether the
token is there) goes through this one reader, so they agree on what is in it and on when the file
is not to be trusted.

The file is the user's own and only the user's: it is ignored when someone else owns it or anyone else can write it,
because a file a stranger could edit must not decide what a server is given. A quote left open anywhere makes the
whole file untrustworthy, so it yields nothing rather than a partial answer.
"""
from __future__ import annotations

import os
import re
import shlex
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nexgen_core.paths import resolve_home, resolve_vault_data

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)")
_CACHE: tuple[tuple, dict[str, str]] = ((), {})

#: The manifest the active MCP configs are rendered from, under the Vault's data root.
MANIFEST_RELATIVE = Path("03-INFRA") / "agent-universal-layer" / "mcp" / "manifest.yaml"


def _strings(value: Any) -> Iterator[str]:
    """Every string inside a manifest entry, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _valid_name(value: Any) -> set[str]:
    """The value when it is a plain environment name, nothing otherwise."""
    return {value} if isinstance(value, str) and _NAME.fullmatch(value) else set()


#: `${NAME}` values the engine itself fills in while rendering: never a key a person stores.
_ENGINE_PROVIDED = frozenset({"AGENT_ENGINE_ROOT", "AGENT_VAULT_DATA", "DEPS_WORKSPACE", "KNOWLEDGE_VAULT_PATH"})

#: Variables the operating system or the session sets: paths and identity, never a key.
_SYSTEM_PROVIDED = frozenset({
    "ALLUSERSPROFILE", "APPDATA", "COMMONPROGRAMFILES", "COMPUTERNAME", "COMSPEC", "HOME", "HOMEDRIVE", "HOMEPATH",
    "HOSTNAME", "LANG", "LOCALAPPDATA", "LOGNAME", "PATH", "PATHEXT", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMW6432",
    "PUBLIC", "PWD", "SHELL", "SYSTEMDRIVE", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "USER", "USERNAME", "USERPROFILE",
    "WINDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "XDG_STATE_HOME",
})


def env_key(name: str, windows: bool | None = None) -> str:
    """A variable name as this system compares it: Windows ignores the letter case, the others do not."""
    return name.upper() if (os.name == "nt" if windows is None else windows) else name


def is_secret_candidate(name: str) -> bool:
    """Whether a name the manifest cites can be a key at all, not one the engine or the system already provides.

    Any letter case, on every system: a shared manifest carries the Windows spellings to Linux too.
    """
    return name.upper() not in _ENGINE_PROVIDED | _SYSTEM_PROVIDED


def manifest_servers(vault_data: Path | None, *, strict: bool = False) -> dict[str, Any]:
    """The manifest's servers after the machine's own state; {} when it cannot be read, or an error when `strict`."""
    from nexgen_core.config import load_mcp_manifest
    from nexgen_core.mcp_state import apply_state_overrides
    from nexgen_core.spaces import node as spaces_node

    root = Path(vault_data) if vault_data is not None else resolve_vault_data()
    manifest = root / MANIFEST_RELATIVE
    if not manifest.is_file():
        return {}
    try:
        servers = spaces_node.effective(load_mcp_manifest(manifest).get("servers", {}), manifest)
        servers = apply_state_overrides(servers)
    except (OSError, ValueError, TypeError):  # nexgen: allow reason="a missing or unreadable manifest loads no name, and must not stop the command the timers launch"
        if strict:
            raise
        return {}
    return servers if isinstance(servers, dict) else {}


_manifest_servers = manifest_servers  # the name the module's own callers use


def env_users(servers: dict[str, Any]) -> dict[str, list[str]]:
    """For every name the active servers declare necessary, the servers that use it (names only, no values)."""
    users: dict[str, set[str]] = {}
    for server, srv in servers.items():
        if not isinstance(srv, dict) or srv.get("enabled") is False:
            continue
        found: set[str] = set()
        auth = srv.get("auth")
        if isinstance(auth, dict):
            found.update(_valid_name(auth.get("env")))
        for field in ("require_env", "url_env"):
            found.update(_valid_name(srv.get(field)))
        for text in _strings(srv):
            found.update(_PLACEHOLDER.findall(text))
        for name in found:
            users.setdefault(name, set()).add(server)
    return {name: sorted(who) for name, who in users.items()}


def _active(servers: dict[str, Any]):
    """The entries the manifest still declares and the machine has not switched off."""
    for srv in servers.values():
        if isinstance(srv, dict) and srv.get("enabled") is not False:
            yield srv


def rendered_env_names(vault_data: Path | None = None) -> set[str]:
    """The names a rendered MCP config references: its `auth.env`, the bearer token field.

    These are the variables a bot's CLI resolves from its own environment (Claude's
    `${NAME}` header, Codex's `bearer_token_env_var`, OpenCode's `{env:NAME}`). A name
    that is not a plain variable name is never accepted, and a missing or unreadable
    manifest yields no names: the deposit then loads nothing rather than everything.
    """
    names: set[str] = set()
    for srv in _active(_manifest_servers(vault_data)):
        auth = srv.get("auth")
        if isinstance(auth, dict):
            names.update(_valid_name(auth.get("env")))
    return names


def needed_env_names(vault_data: Path | None = None) -> set[str]:
    """Every name the manifest declares necessary.

    Wider than :func:`rendered_env_names` by the `require_env` gates, the `url_env`
    names and every `${NAME}` placeholder: the commands the timers launch render the
    configs and need those to decide which server mounts and how it is addressed.
    """
    names: set[str] = set()
    for srv in _active(_manifest_servers(vault_data)):
        auth = srv.get("auth")
        if isinstance(auth, dict):
            names.update(_valid_name(auth.get("env")))
        for field in ("require_env", "url_env"):
            names.update(_valid_name(srv.get(field)))
        for text in _strings(srv):
            names.update(_PLACEHOLDER.findall(text))
    return names


def deposit_path() -> Path:
    return Path(os.environ.get("NEXGEN_SECRETS_ENV") or str(resolve_home() / ".config" / "nexgen" / "secrets.env"))


def read_deposit() -> dict[str, str]:
    """Every `export NAME=value` in the deposit's materialized file, or {} if it is absent or not to be trusted."""
    global _CACHE
    path = deposit_path()
    try:
        info = path.stat()
    except OSError:
        return {}
    if os.name != "nt" and (info.st_uid != os.getuid() or info.st_mode & 0o022):
        return {}
    signature = ((str(path), info.st_mtime_ns, info.st_size),)
    if signature == _CACHE[0]:
        return _CACHE[1]
    values: dict[str, str] = {}
    try:
        tokens = shlex.split(path.read_text(encoding="utf-8"), comments=True)
    except (OSError, ValueError):
        tokens = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "export" and index + 1 < len(tokens):
            index += 1
            token = tokens[index]
        key, sep, value = token.partition("=")
        if sep and _NAME.fullmatch(key):
            values[key] = value
        index += 1
    _CACHE = (signature, values)
    return values


def names_here() -> set[str]:
    """The names of the variables this computer has, in the environment or in the deposit; never a value."""
    stored = {name for name, value in read_deposit().items() if value}
    return {env_key(name) for name in stored | {name for name, value in os.environ.items() if value}}


def is_here(name: str) -> bool:
    """The one answer to "does this computer have this variable", for every check that asks."""
    return env_key(name) in names_here()


def load_deposit_into_environment() -> None:
    """Put the deposit's declared keys into this process, without replacing what it already has.

    systemd's `EnvironmentFile=` cannot read this file: its lines are `export NAME=value`,
    which systemd rejects as an invalid assignment, so a unit that named it gave the
    scheduled command nothing. The commands the timers launch therefore load it here, at
    their entry point, through the same reader every other consumer uses. Only the names
    the manifest declares are loaded: the deposit also holds
    provider keys such as `ANTHROPIC_API_KEY`, and putting those in the environment
    switches a CLI from its subscription to the paid API without anyone deciding it.
    A value already in the environment wins: the unit and the person's shell are explicit.
    """
    wanted = needed_env_names()
    for key, value in read_deposit().items():
        if key in wanted:
            os.environ.setdefault(key, value)
