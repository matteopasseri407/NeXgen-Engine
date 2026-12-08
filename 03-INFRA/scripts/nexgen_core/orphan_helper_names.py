"""Which configured MCP server an orphaned helper belongs to.

One job: match a helper's command line against the manifest and answer the server's name, so the person
reads a name instead of a program path and an address. A line that fits no server, or more than one, has
no name.
"""
from __future__ import annotations

import re
from typing import Any

from nexgen_core import deposit_env

BRIDGE = "mcp-http-bridge.mjs"


def configured() -> dict[str, Any]:
    """The servers the manifest declares on this computer; none when it cannot be read."""
    return deposit_env.manifest_servers(None)


def _marks(spec: dict[str, Any]) -> set[str]:
    """The arguments that tell a stdio server apart: its package or script, without version or folder."""
    marks = set()
    for arg in spec.get("args") or ():
        text = str(arg).replace("\\", "/")
        if text.endswith((".py", ".mjs", ".js")):
            text = text.rsplit("/", 1)[-1]
        text = re.sub(r"(?<=.)@[^/@]*$", "", text)
        if ("mcp" in text.lower() or "server-" in text) and text != BRIDGE and " " not in text:
            marks.add(text)
    return marks


def _fits(words: list[str], spec: dict[str, Any]) -> bool:
    """Whether this command line is how that server is started."""
    line = " ".join(words).replace("\\", "/")
    at = next((i for i, word in enumerate(words) if word.endswith(BRIDGE)), None)
    if at is None:
        return any(re.search(rf"(?<![\w-]){re.escape(mark)}(?![\w-])", line) for mark in _marks(spec))
    given = words[at + 1:at + 3] + ["", ""]
    auth = spec.get("auth")
    variable = auth.get("env") if isinstance(auth, dict) else None
    return given[0] == spec.get("url") or bool(variable) and given[1] == variable


def name(orphans: list, servers: dict[str, Any] | None = None) -> None:
    """Set each orphan's `server` to the one configured server its command line fits."""
    servers = configured() if servers is None and orphans else servers or {}
    for orphan in orphans:
        found = [server for server, spec in servers.items()
                 if isinstance(spec, dict) and _fits(list(orphan.words), spec)]
        orphan.server = found[0] if len(found) == 1 else ""
