"""A skill or server declared twice in the same manifest: said out loud, never rewritten.

One job: find the entries a manifest declares more than once. YAML keeps the last one in silence, so the
first block is dead text that looks alive: someone edits it, nothing changes, and the update watch pins
the other. The finding names the entry and the two lines; deciding which one stays is the owner's.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, skills_manifest
from nexgen_core.report import CheckOutcome, Severity

#: The key that holds the entries, per manifest.
_SECTIONS = ((skills_manifest, "skills"), (mcp_manifest, "servers"))


def _duplicates(path: Path, section: str) -> list[tuple[str, int, int]]:
    """(entry, first line, repeated line) for every entry declared twice under `section`."""
    try:
        root = yaml.compose(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):  # nexgen: allow reason="an unreadable manifest is reported by its own manifest check; this one only looks for repeats"
        return []
    if not isinstance(root, yaml.MappingNode):
        return []
    seen: dict[str, int] = {}
    found: list[tuple[str, int, int]] = []
    for key, value in root.value:
        if key.value != section or not isinstance(value, yaml.MappingNode):
            continue
        for entry, _body in value.value:
            line = entry.start_mark.line + 1
            if entry.value in seen:
                found.append((entry.value, seen[entry.value], line))
            else:
                seen[entry.value] = line
    return found


def check_duplicate_entries(vault: Path) -> CheckOutcome:
    """Warns once per entry a manifest declares twice, with the file and both lines."""
    problems = []
    for locate, section in _SECTIONS:
        path = locate(vault)
        problems += [t("'{name}' is declared twice in {file} (lines {first} and {second}): only the second counts.",
                       name=name, file=path.name, first=first, second=second)
                     for name, first, second in _duplicates(path, section)]
    if not problems:
        return CheckOutcome(id="manifest.duplicate_entries", severity=Severity.OK,
                            message=t("No skill or MCP server is declared twice."))
    return CheckOutcome(
        id="manifest.duplicate_entries", severity=Severity.WARN, message=" ".join(problems),
        action=t("Open the file and delete the block you do not mean: the update watch pins the second one."),
    )
