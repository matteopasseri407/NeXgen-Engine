"""A skill, a server or any key declared twice in the same manifest: said out loud, never rewritten.

One job: find the keys a manifest declares more than once. YAML keeps the last one in silence, so the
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
    """(key, first line, repeated line) for every key a mapping repeats, at any depth.

    An entry is named by its own name; a key inside an entry by the dotted path from it (`outlook.command`).
    """
    try:
        root = yaml.compose(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):  # nexgen: allow reason="an unreadable manifest is reported by its own manifest check; this one only looks for repeats"
        return []
    found: list[tuple[str, int, int]] = []

    def walk(node: yaml.Node, trail: tuple[str, ...]) -> None:
        if isinstance(node, yaml.SequenceNode):
            for item in node.value:
                walk(item, trail)
        elif isinstance(node, yaml.MappingNode):
            seen: dict[str, int] = {}
            for key, value in node.value:
                line = key.start_mark.line + 1
                name = ".".join((*trail, str(key.value)))
                if key.value in seen:
                    found.append((name, seen[key.value], line))
                else:
                    seen[key.value] = line
                walk(value, trail if (not trail and key.value == section) else (*trail, str(key.value)))

    if root is not None:
        walk(root, ())
    return found


def duplicate_notes(vault: Path) -> list[str]:
    """One sentence per repeated key in either manifest: what a command that rewrites the file tells the person."""
    return [
        t("'{name}' is declared twice in {file} (lines {first} and {second}): only the second counts.",
          name=name, file=locate(vault).name, first=first, second=second)
        for locate, section in _SECTIONS for name, first, second in _duplicates(locate(vault), section)
    ]


def check_duplicate_entries(vault: Path) -> CheckOutcome:
    """Warns once per entry a manifest declares twice, with the file and both lines."""
    problems = duplicate_notes(vault)
    if not problems:
        return CheckOutcome(id="manifest.duplicate_entries", severity=Severity.OK,
                            message=t("No skill or MCP server is declared twice."))
    return CheckOutcome(
        id="manifest.duplicate_entries", severity=Severity.WARN, message=" ".join(problems),
        action=t("Open the file and delete the block you do not mean: the update watch pins the second one."),
    )
