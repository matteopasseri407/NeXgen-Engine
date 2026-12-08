"""Which keys the manifest needs that this machine does not have, by name.

One job: compare the names the active servers declare (`auth.env`, `require_env`, `url_env`, `${NAME}`
placeholders) with the deposit and the process environment, and say which are missing and which servers use
each. Names the engine or the system provides are not keys and are left out; on Windows the letter case of a
name does not count. It reads names and nothing else: a value never leaves `read_deposit` here, and no length or prefix of
one is kept, so the answer can be shown to a person or to a bot in a chat as it is.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core import deposit_env


class SecretStatusError(Exception):
    """The manifest could not be read, so what is missing cannot be said."""


def status(vault_data: Path | None = None) -> dict:
    """`{"missing": [{"name", "used_by"}], "present": count}`; names only."""
    from nexgen_core.paths import resolve_vault_data

    root = Path(vault_data) if vault_data is not None else resolve_vault_data()
    manifest = root / deposit_env.MANIFEST_RELATIVE
    if not manifest.is_file():
        raise SecretStatusError(str(manifest))
    servers = deposit_env.manifest_servers(root, strict=True)
    users = {name: who for name, who in deposit_env.env_users(servers).items() if deposit_env.is_secret_candidate(name)}
    stored = set(deposit_env.read_deposit()) | {name for name, value in os.environ.items() if value}
    have = {deposit_env.env_key(name) for name in stored}
    missing = [{"name": name, "used_by": sorted(users[name])} for name in sorted(users)
               if deposit_env.env_key(name) not in have]
    return {"missing": missing, "present": len(users) - len(missing)}
