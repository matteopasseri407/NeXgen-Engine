"""The role of this machine: the always-on server, or a workstation.

nexgen: one-job reason="record and read the one fact that says whether this machine is the always-on server, kept outside the vault"
One job: record which role configured this machine, and read it back.

The rest of the engine has to know whether this machine is the always-on one: on a
server the vault's clone is read-only, and `nexgen deploy` rebuilds the stack only
where it runs. A marker kept only inside the vault would be reverted by the next
pull that makes it read-only in the first place, so the role is written to the
machine's own state, and `nexgen role set` is the one command that records it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_state_dir

#: The two roles, as the words `nexgen role set` accepts and this module records.
SERVER_ROLE = "server"
WORKSTATION_ROLE = "workstation"
ROLES = (SERVER_ROLE, WORKSTATION_ROLE)

#: The `machines` value a server's user profile carries. It is the older half of
#: the record: machines configured before the role file existed carry only this,
#: and it is still read back as a fallback.
SERVER_MACHINES = "primary (server)"
_SERVER_PROFILE_MARKER = re.compile(
    rf"^- \*\*machines\*\*: `{re.escape(SERVER_MACHINES)}`", re.MULTILINE
)


def role_record_path(home: Path | None = None) -> Path:
    """Where this machine's role is recorded: machine-local state, never synced."""
    return resolve_state_dir(home) / "nexgen" / "role.json"


def declare_role(role: str, home: Path | None = None) -> bool:
    """Records the role of this machine, and says whether it could.

    A failed write is not a failed command: the profile carries the older marker
    the rest of the engine falls back on.
    """
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; expected one of {ROLES}")
    path = role_record_path(home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps({"role": role}, indent=2) + "\n")
    except OSError:  # nexgen: allow reason="a machine that cannot record its role is told so by the caller, and the profile marker is the fallback"
        return False
    return True


def declared_role(home: Path | None = None, vault_root: Path | None = None) -> str | None:
    """The role recorded on this machine, or None when nothing says.

    The role file wins, because it is the machine's own answer and survives a
    vault whose files are replaced by a pull. The profile's `machines` marker
    is the fallback for machines installed before that file existed.
    """
    try:
        raw = json.loads(role_record_path(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = None
    role = raw.get("role") if isinstance(raw, dict) else None
    if isinstance(role, str) and role in ROLES:
        return role
    if vault_root is not None:
        profile = Path(vault_root) / "99-INDEX" / "USER-PROFILE.md"
        try:
            text = profile.read_text(encoding="utf-8")
        except OSError:  # nexgen: allow reason="no readable profile means this older marker says nothing, and the role file already answered"
            return None
        if _SERVER_PROFILE_MARKER.search(text):
            return SERVER_ROLE
    return None
