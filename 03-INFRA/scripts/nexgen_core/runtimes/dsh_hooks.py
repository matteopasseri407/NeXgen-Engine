"""Links the save reminders into the DeepSeek Harness profiles that carry its Claude Code hook bridge.

The bridge, `@deepseek-ai/dsh-hooks-claude-code`, is an optional package the person adds to one profile with
`dsh plugin add`, together with `@deepseek-ai/dsh-hook-protocol`; the engine installs nothing. Where it is, one `insert` row in that profile's patch points the
bridge at a hook file of ours under `$DSH_HOME/nexgen-hooks`. Where it is not, nothing is written, and a row
left behind by a removed package is taken back, because a row naming a missing package breaks the profile.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from nexgen_core.mcp_render.dsh_profiles import dump_yaml, load_yaml, served_patches
from nexgen_core.paths import dsh_home
from nexgen_core.save_reminders import CHECKPOINT_NAME, SCRIPT_NAME

BRIDGE_PACKAGE = "@deepseek-ai/dsh-hooks-claude-code"
PROTOCOL_PACKAGE = "@deepseek-ai/dsh-hook-protocol"
ROW_ID = "nexgen-save-reminder"
HOOKS_FILE = "hooks.json"
#: The bridge has no `PreCompact`.
EVENTS = ("SessionStart", "Stop")
#: The bridge runs a hook inside the agent's sandbox: on Windows one took 2 to 7 seconds to answer.
TIMEOUT_SECONDS = 30


def hooks_dir(home: Path) -> Path:
    return dsh_home(home) / "nexgen-hooks"


def bridge_installed(patch: Path) -> bool:
    """Whether the profile that owns `patch` has the bridge and the library it imports but does not bring."""
    modules = patch.parent / "node_modules"
    return all((modules / name / "package.json").is_file() for name in (BRIDGE_PACKAGE, PROTOCOL_PACKAGE))


def hooks_text(directory: Path) -> str:
    """The Claude Code shaped hook file the bridge reads; forward slashes work in every shell it may use."""
    def node(name: str, *args: str) -> list[dict[str, Any]]:
        command = " ".join(["node", f'"{(directory / name).as_posix()}"', *args])
        return [{"hooks": [{"type": "command", "command": command, "timeout": TIMEOUT_SECONDS}]}]

    return json.dumps({"hooks": {
        "SessionStart": node(CHECKPOINT_NAME, "claude"),
        "Stop": node(SCRIPT_NAME, "dsh", "stop", f'"{(directory.parent / "sessions").as_posix()}"'),
    }}, indent=2) + "\n"


def _row(directory: Path) -> dict[str, Any]:
    return {"id": ROW_ID, "name": BRIDGE_PACKAGE, "config": {"configPath": (directory / HOOKS_FILE).as_posix()}}


def _is_ours(row: Any) -> bool:
    return isinstance(row, dict) and row.get("id") == ROW_ID


def _entries(patch: Path) -> list[Any]:
    data = load_yaml(patch.read_text(encoding="utf-8-sig"))
    if data is not None and not isinstance(data, list):
        raise ValueError(f"Could not parse {patch}: expected a YAML list of patch entries")
    return data or []


def linked_row(patch: Path) -> dict[str, Any] | None:
    """Our row as the patch holds it, or None; a patch that never names it is not even parsed."""
    if ROW_ID not in patch.read_text(encoding="utf-8-sig"):
        return None
    for entry in _entries(patch):
        inserted = entry.get("insert") if isinstance(entry, dict) else None
        for row in inserted if isinstance(inserted, list) else []:
            if _is_ours(row):
                return row
    return None


def _without_ours(entries: list[Any]) -> list[Any]:
    kept: list[Any] = []
    for entry in entries:
        inserted = entry.get("insert") if isinstance(entry, dict) else None
        if not isinstance(inserted, list) or not any(_is_ours(row) for row in inserted):
            kept.append(entry)
        elif others := [row for row in inserted if not _is_ours(row)]:
            kept.append({**entry, "insert": others})
    return kept


def relinked_text(patch: Path, directory: Path, link: bool) -> str | None:
    """The patch with our row added or taken back, or None when it already says what it should."""
    wanted = _row(directory) if link else None
    if linked_row(patch) == wanted:
        return None
    entries = _without_ours(_entries(patch))
    if wanted:
        entries.append({"insert": [wanted]})
    comments = []
    for line in patch.read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            break
        comments.append(line)
    head = "\n".join(comments).rstrip()
    return (head + "\n" if head else "") + dump_yaml(entries)


def _has_row(patch: Path) -> bool:
    try:
        return linked_row(patch) is not None
    except (OSError, ValueError, yaml.YAMLError):  # nexgen: allow reason="an unreadable patch links nothing; the sync refuses it by name and the MCP drift check reports it"
        return False


def profile_states(home: Path) -> list[tuple[str, bool, bool]]:
    """`(profile, has the bridge package, has our row)` for every served profile on this machine."""
    return [
        (profile, bridge_installed(patch), _has_row(patch))
        for profile, patch in served_patches(home)
    ]


def pending(home: Path, enabled: bool) -> tuple[list[str], list[str]]:
    """The profiles a sync would link, and those it would unlink."""
    states = profile_states(home)
    link = [name for name, bridge, row in states if enabled and bridge and not row]
    unlink = [name for name, bridge, row in states if row and not (enabled and bridge)]
    return link, unlink


def linked_events(home: Path) -> tuple[str, ...]:
    """The reminder events that run: every profile with the bridge is linked, and the hook file is there."""
    with_bridge = [row for _name, bridge, row in profile_states(home) if bridge]
    complete = bool(with_bridge) and all(with_bridge) and (hooks_dir(home) / HOOKS_FILE).is_file()
    return EVENTS if complete else ()
