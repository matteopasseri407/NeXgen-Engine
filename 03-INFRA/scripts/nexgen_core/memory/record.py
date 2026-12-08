"""Which form the memory of this computer has: written down once, read by everyone.

One job: keep the answer of the installer in the machine's own state (never in the Vault,
which travels between computers) and, for an installation older than this record, say what
can be told from the computer itself. No secret is ever stored here: an address, names.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_state_dir

MINIMAL = "minimal"
SERVER = "server"
COMPANY = "company"
NONE = "none"
FORMS = (MINIMAL, SERVER, COMPANY)

#: The names the common memory has always had on a computer.
URL_VARIABLE = "VAULT_LIBRARY_URL"
TOKEN_VARIABLE = "VAULT_LIBRARY_TOKEN"


@dataclass(frozen=True)
class Memory:
    """The memory of this computer as it is now."""

    form: str = NONE
    recorded: bool = False
    url: str = ""
    #: The form the person is moving to while the server is not ready yet.
    pending: str = ""
    computer: str = ""
    role: str = ""
    spaces: tuple[str, ...] = ()


def record_path(home: Path | None = None) -> Path:
    return resolve_state_dir(home) / "nexgen" / "memory.json"


def save(memory: Memory, home: Path | None = None) -> None:
    """Writes the record; an OSError is the caller's to report."""
    path = record_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "form": memory.form, "url": memory.url, "pending": memory.pending,
        "computer": memory.computer, "role": memory.role, "spaces": list(memory.spaces),
    }
    atomic_write_text(path, json.dumps(body, indent=2) + "\n")


def load(home: Path | None = None) -> Memory | None:
    """The record of this computer, or None when there is none or it cannot be read."""
    try:
        data = json.loads(record_path(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no readable record means an installation from before the record: the computer is asked instead"
        return None
    if not isinstance(data, dict) or data.get("form") not in (*FORMS, NONE):
        return None
    spaces = data.get("spaces")
    return Memory(
        form=data["form"], recorded=True, url=str(data.get("url") or ""), pending=str(data.get("pending") or ""),
        computer=str(data.get("computer") or ""), role=str(data.get("role") or ""),
        spaces=tuple(str(s) for s in spaces) if isinstance(spaces, list) else (),
    )


def current(home: Path | None = None) -> Memory:
    """The recorded form; without a record, a server address already set means the server form."""
    found = load(home)
    if found is not None:
        return found
    from nexgen_core.memory.machine_env import visible

    if visible(URL_VARIABLE, home):
        return Memory(form=SERVER, url=os.environ.get(URL_VARIABLE, ""))
    return Memory()


def already_installed(vault: Path, home: Path | None = None) -> bool:
    """Whether someone set this up before: a record, or a profile that is no longer the empty template."""
    if load(home) is not None:
        return True
    try:
        text = (Path(vault) / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    except OSError:  # nexgen: allow reason="no profile is a vault nobody has set up yet"
        return False
    return "- **profile**: `" in text and "- **profile**: `[" not in text
