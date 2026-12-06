"""A photograph of the doctor checks a third-party update could break, taken before and after it.

One job: say which skill and MCP checks got worse between two photographs. The update module puts every
pin back when this list is not empty: a pin that makes the doctor worse is a pin nobody asked for.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.report import Severity

#: The checks that judge what an update changes: the manifests, what was written from them, and whether the
#: servers' commands and secrets still resolve. The ones that start backends or fetch (reachability, git
#: alignment) are left out: they say nothing about this update and make the photograph slow.
SNAPSHOT_CHECKS = frozenset({
    "skills.manifest", "skills.library_and_index", "skills.not_materialized", "skills.pin_freshness",
    "skills.view_drift", "skills.manifest_semantics",
    "mcp.manifest", "mcp.rendered_configs", "mcp.rendered_content", "mcp.commands", "mcp.unresolved_refs",
    "mcp.placement",
})

#: How bad each severity is; a check is worse when its number grew.
_RANK = {"ok": 0, "undetermined": 1, "warn": 2, "broken": 3}


def take(home: Path, vault_data: Path, state_dir: Path) -> dict[str, str]:
    """The photograph: {outcome id: severity} of the checks above, read-only and in order, on this machine now."""
    from nexgen_core import doctor
    from nexgen_core.checks import schedule

    doc = doctor.Doctor(vault_data=vault_data, state_dir=state_dir, home=home)
    registered: list[schedule.Check] = []

    def register(check_id: str, produce, resource: str | None = None) -> None:
        registered.append(schedule.Check(check_id, produce, resource))

    doctor._mcp_and_module_checks(register, doc)
    doctor._skill_checks(register, doc)
    report = schedule.run_in_order([c for c in registered if c.id in SNAPSHOT_CHECKS])
    return {outcome.id: Severity(outcome.severity).value for outcome in report.outcomes}


def worsened(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """The checks that are worse after than before; a check that appeared counts against `ok`."""
    return sorted(check for check, severity in after.items()
                  if _RANK.get(severity, 0) > _RANK.get(before.get(check, "ok"), 0))
