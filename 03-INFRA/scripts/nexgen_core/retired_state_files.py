"""Cleans the machine state of retired features.

One job: delete the caches and records of the quota, spend, adoption and notice code that is gone, by exact name,
and rewrite a machine role 4.0 no longer has. Nothing is matched by pattern.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from nexgen_core import roles
from nexgen_core.i18n import t

#: Paths under the state directory that only retired code read.
ORPHANS = (
    ("openclaw-adopt-state.json",),
    ("agy-usage.json",),
    ("nexgen", "ccusage-openclaw.json"),
    ("nexgen", "tokscale-usage.json"),
    ("nexgen", "update-status.json"),
)
#: The 3.x roles of a person's own computer, which 4.0 calls a workstation.
RETIRED_ROLES = ("standalone", "node")


def retire(home: Path, state_dir: Path, log: Callable[[str], None]) -> None:
    """Deletes the orphans that are there, then fixes the role record."""
    removed = []
    for parts in ORPHANS:
        path = state_dir.joinpath(*parts)
        if path.is_file():
            path.unlink()
            removed.append(path.name)
    if removed:
        log(t("Removed state files of retired features: {names}", names=", ".join(removed)))
    try:
        record = json.loads(roles.role_record_path(home).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):  # nexgen: allow reason="no readable role record means there is no retired role to rewrite"
        return
    if isinstance(record, dict) and record.get("role") in RETIRED_ROLES:
        if roles.declare_role(roles.WORKSTATION_ROLE, home):
            log(t("Recorded this machine's role as workstation: '{role}' no longer exists", role=record["role"]))
