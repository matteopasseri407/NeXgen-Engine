"""Cross-domain helpers the MCP and the skills checks both need.

Command resolution, the manifest `orphans_allowlist` parser and the declared
`deps:` verification loop are used by two check domains, so they live here
instead of inside either one of them.
"""
from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from pathlib import Path

logger = logging.getLogger("nexgen.checks.mcp")


# ---------------------------------------------------------------------------
# SHARED helpers (cross-domain: executable deps and orphans allowlist)
# ---------------------------------------------------------------------------

def _command_resolves(command: str, home: Path) -> bool:
    """Whether a CLI could actually start this command: on PATH, or a file that exists."""
    if not command:
        return False
    expanded = Path(command).expanduser()
    if expanded.is_absolute() or "/" in command or "\\" in command:
        return expanded.is_file()
    return shutil.which(command) is not None


def _allowlist_from_raw(raw: dict | None, manifest_path: Path, *, coerce: bool = False) -> set[str]:
    """Shared parsing of the manifest's own `orphans_allowlist` key.

    Cross-domain helper used by both the MCP and the skills checks: an entry
    is either a bare name (exempt everywhere) or `cli:name` (exempt on that
    CLI only). Anything malformed is ignored, never fatal: an allowlist must
    not become a second way to break the manifest. With `coerce=False`
    (MCP spelling) only non-empty strings are kept and the rest is warned
    about; with `coerce=True` (skills spelling) entries are stringified
    first, preserving the historical skills behaviour byte for byte.
    """
    entries = (raw or {}).get("orphans_allowlist")
    if not isinstance(entries, list):
        return set()
    allowed: set[str] = set()
    for entry in entries:
        if coerce:
            text = str(entry).strip()
            if text:
                allowed.add(text)
        elif isinstance(entry, str) and entry.strip():
            allowed.add(entry.strip())
        else:
            logger.warning("Ignoring invalid orphans_allowlist entry in %s: %r", manifest_path, entry)
    return allowed


def _collect_dep_problems(
    entries: dict | None, state_dir: Path, *, label: Callable[[str], str] | None = None
) -> list[str]:
    """Shared verification loop for declared `deps:` blocks.

    Cross-domain helper used by both the MCP and the skills checks:
    verification only, never installs. Each entry holding a dict `deps:`
    is checked offline-safe via `ensure_deps(..., install=False)`; the
    `label` maps the entry name to the `server` label `ensure_deps`
    reports (MCP passes the bare name, skills pass `skill <name>`).
    Returns `"<name>: <error>"` strings in manifest order.
    """
    from nexgen_core.provision import ensure_deps

    problems: list[str] = []
    for name, entry in (entries or {}).items():
        deps = entry.get("deps")
        if not isinstance(deps, dict):
            continue
        server = label(name) if label is not None else name
        _, error = ensure_deps(deps, state_dir, install=False, server=server)
        if error:
            problems.append(f"{name}: {error}")
    return problems
