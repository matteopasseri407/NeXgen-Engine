"""The engine's own skills as the person's skills manifest declares them.

One job: compare the manifest with what this engine ships. A manifest is seeded once, so a skill a later release
adds is missing from it, and the shipped instructions then point at a skill the machine does not have.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

from nexgen_core.config import load_mcp_manifest, load_skills_manifest
from nexgen_core.i18n import t
from nexgen_core.manifest_text import entry_span
from nexgen_core.modules import modules_state
from nexgen_core.paths import mcp_manifest, skills_manifest
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.skill_manifest import shipped_skills_root

EXAMPLE = "skills.manifest.yaml.example"


def _block(text: str, name: str) -> str | None:
    """The entry's own lines in the example, without the blank lines and comments that introduce the next one."""
    span = entry_span(text, name)
    if span is None:
        return None
    lines = text[span[0]:span[1]].splitlines()
    while lines and not lines[-1].startswith(("    ", f"  {name}:")):
        lines.pop()
    return "".join(f"{line}\n" for line in lines)


def missing_engine_skills(vault_data: Path, engine_root: Path) -> dict[str, str]:
    """name -> its block in the example, for each skill this engine ships that the manifest does not declare."""
    shipped = shipped_skills_root(engine_root)
    manifest = skills_manifest(vault_data)
    if shipped is None or not manifest.is_file() or not (shipped / EXAMPLE).is_file():
        return {}
    text = (shipped / EXAMPLE).read_text(encoding="utf-8")
    offered = load_skills_manifest(shipped / EXAMPLE).get("skills") or {}
    declared = load_skills_manifest(manifest).get("skills") or {}
    blocks = {
        name: _block(text, name) for name, raw in offered.items()
        if name not in declared and isinstance(raw, dict) and raw.get("origin") == "engine"
        and (shipped / name / "SKILL.md").is_file()
    }
    return {name: block for name, block in blocks.items() if block}


def check_engine_skills_declared(vault_data: Path, engine_root: Path) -> CheckOutcome:
    """WARN, with the command that adds them, when the manifest lacks skills this engine ships."""
    missing = missing_engine_skills(vault_data, engine_root)
    if not missing:
        return CheckOutcome(id="skills.engine_undeclared", severity=Severity.OK,
                            message=t("The skills manifest declares every skill this engine ships."))
    return CheckOutcome(
        id="skills.engine_undeclared",
        severity=Severity.WARN,
        message=t("The skills manifest does not declare these engine skills: {names}.", names=", ".join(missing)),
        action=t("Run 'nexgen doctor --fix --dry-run' to see the change, then 'nexgen doctor --fix' and 'nexgen sync'."),
    )


def _server_is_on(vault_data: Path, name: str) -> bool:
    """Declared with at least one target, and with every environment name it requires."""
    manifest = mcp_manifest(vault_data)
    server = (load_mcp_manifest(manifest).get("servers") or {}).get(name) if manifest.is_file() else None
    if not isinstance(server, dict) or not server.get("targets"):
        return False
    needed = server.get("require_env") or []
    return all(os.environ.get(key) for key in ([needed] if isinstance(needed, str) else needed))


def companion_skill_notes(vault_data: Path, engine_root: Path) -> list[str]:
    """One line per companion skill that is off while its module or server is on (table: `modules.yaml`)."""
    try:
        catalog = Path(engine_root) / "agent-universal-layer" / "modules" / "modules.yaml"
        table = (yaml.safe_load(catalog.read_text(encoding="utf-8")) or {}).get("companion_skills") or {}
        declared = load_skills_manifest(skills_manifest(vault_data)).get("skills") or {}
        on = {
            item.module.id for item in modules_state(vault_data, engine_root)
            if (item.declared or item.state) in ("local", "remote")
        }
        notes = []
        for skill, gate in table.items():
            entry = declared.get(skill)
            if not isinstance(entry, dict) or entry.get("targets"):
                continue
            module, server = gate.get("module"), gate.get("server")
            if module in on or (server and _server_is_on(vault_data, server)):
                notes.append(t(
                    "'{owner}' is on and its skill '{skill}' is off. To turn it on: "
                    "nexgen skill target {skill} --cli claude on (repeat for each CLI you use).",
                    owner=module or server, skill=skill,
                ))
        return notes
    except Exception:  # nexgen: allow reason="an unreadable manifest or catalog is reported by its own check; this is only a hint"
        return []
