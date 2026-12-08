"""The minimal form: the `vault-library` connector of this computer starts the notes server itself.

One job: point the connector at `serve.py` on this computer, or give it back to the manifest.
It is a machine-local override (`mcp-state.json`), so the manifest in the Vault, which other
computers share, stays untouched. Each assistant starts its own copy over stdio and closes it
when it ends: no port, no token, nothing to start again after a reboot.
"""
from __future__ import annotations

import sys
from pathlib import Path

from nexgen_core.mcp_state import load_mcp_state, save_mcp_state
from nexgen_core.paths import resolve_runtime_dir
from nexgen_core.runtime import runtime_python

CONNECTOR = "vault-library"
LAUNCHER = "${AGENT_ENGINE_ROOT}/scripts/nexgen_core/memory/serve.py"


def interpreter(home: Path | None = None) -> str:
    """The engine's own Python, which has the libraries of the server; this one when there is none."""
    own = runtime_python(resolve_runtime_dir(home))
    return str(own if own.is_file() else Path(sys.executable))


def override(home: Path | None = None) -> dict:
    """What replaces the manifest's server address on this computer.

    The four `None` keys blank the HTTP half of the manifest entry: the merge is key by key.
    """
    return {
        "transport": "stdio",
        "command": interpreter(home),
        "args": [LAUNCHER, "--vault", "${AGENT_VAULT_DATA}"],
        "url": None, "url_env": None, "auth": None, "require_env": None,
    }


def without_replaced(servers: dict, home: Path | None = None) -> dict:
    """The declared servers a check has to ask keys for: not the one this computer serves itself."""
    if not connected(home):
        return servers
    return {name: server for name, server in servers.items() if name != CONNECTOR}


def connected(home: Path | None = None) -> bool:
    entry = load_mcp_state(home).get("servers", {}).get(CONNECTOR)
    return isinstance(entry, dict) and LAUNCHER in (entry.get("args") or [])


def connect(home: Path | None = None) -> None:
    state = load_mcp_state(home)
    servers = state.setdefault("servers", {})
    servers[CONNECTOR] = {**servers.get(CONNECTOR, {}), **override(home)}
    save_mcp_state(state, home)


def disconnect(home: Path | None = None) -> None:
    """Removes only the keys this module wrote: a person's own switch on the connector stays."""
    if not connected(home):
        return
    state = load_mcp_state(home)
    entry = state["servers"][CONNECTOR]
    for key in override(home):
        entry.pop(key, None)
    if not entry:
        del state["servers"][CONNECTOR]
    save_mcp_state(state, home)
