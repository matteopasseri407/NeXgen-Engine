"""Which keys the manifest needs that this machine does not have, by name.

One job: compare the names the active servers declare (`auth.env`, `require_env`, `url_env`, `${NAME}`
placeholders) with the deposit and the process environment, and say which are missing and which servers use
each. Names the engine or the system provides are not keys and are left out; on Windows the letter case of a
name does not count. It reads names and nothing else: a value never leaves `read_deposit` here, and no length or prefix of
one is kept, so the answer can be shown to a person or to a bot in a chat as it is.
"""
from __future__ import annotations

import re
from pathlib import Path

from nexgen_core import deposit_env, secret_shapes
from nexgen_core.spaces import node as spaces_node
from nexgen_core.spaces.model import env_names
from nexgen_core.stack.services import SERVICES

SECRET = "secret"
CONFIG = "config"
#: The address of a notes server: not a secret, and still typed with `secret set` (docs/spaces.md).
_NOTES_ADDRESS = re.compile(r"VAULT_[A-Z0-9_]+_URL")


class SecretStatusError(Exception):
    """The manifest could not be read, so what is missing cannot be said."""


def _kind(name: str, bearer: set[str]) -> str:
    """A secret is a bearer key some server declares, or a name that says it holds one."""
    return SECRET if name in bearer or secret_shapes.is_secret_name(name) else CONFIG


def _command(name: str, kind: str, space_names: set[str]) -> str | None:
    """The engine's command that provides the variable, or None when it has none."""
    if name in space_names:
        return f"nexgen secret set {name} --this-host"
    if kind == SECRET or _NOTES_ADDRESS.fullmatch(name):
        return f"nexgen secret set {name}"
    service = next((s.name for s in SERVICES if name in s.exports), None)
    return f"nexgen stack up {service}" if service else None


def status(vault_data: Path | None = None) -> dict:
    """`{"missing": [{"name", "used_by", "kind", "command"}], "present": count}`; names only."""
    from nexgen_core.paths import resolve_vault_data

    root = Path(vault_data) if vault_data is not None else resolve_vault_data()
    manifest = root / deposit_env.MANIFEST_RELATIVE
    if not manifest.is_file():
        raise SecretStatusError(str(manifest))
    servers = deposit_env.manifest_servers(root, strict=True)
    users = {name: who for name, who in deposit_env.env_users(servers).items() if deposit_env.is_secret_candidate(name)}
    have = deposit_env.names_here()
    bearer = {auth["env"] for srv in servers.values() if isinstance(srv, dict)
              for auth in [srv.get("auth")] if isinstance(auth, dict) and auth.get("env")}
    registry = spaces_node.registry_of_vault(root)
    spaces = {name for space in (registry.spaces if registry else {}) for name in env_names(space)}
    missing = []
    for name in sorted(users):
        if deposit_env.env_key(name) not in have:
            kind = _kind(name, bearer)
            missing.append({"name": name, "used_by": sorted(users[name]), "kind": kind,
                            "command": _command(name, kind, spaces)})
    return {"missing": missing, "present": len(users) - len(missing)}
