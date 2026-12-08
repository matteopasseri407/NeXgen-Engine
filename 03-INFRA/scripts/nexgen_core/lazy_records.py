"""What the gateway leaves on this machine about the servers behind it: its log of actions and their tool names.

One job: say where those two files are, write the tool names and read both back. The gateway writes them and
`nexgen mcp plan --inside` reads them, so the view never has to start a server to know what it offers or
whether it is used. Both files stay in the machine's state directory and hold names, never arguments or values.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from nexgen_core.files import write_private_text
from nexgen_core.paths import resolve_state_dir

AUDIT_NAME = "lazy-mcp-audit.jsonl"
TOOLS_NAME = "lazy-mcp-tools.json"

#: The actions that name a tool the server really has: a refused request carries whatever the model typed.
_NAMES_A_TOOL = ("load", "call")


def audit_log_path() -> Path:
    """The gateway's log, by the same rule the gateway uses: `LAZY_MCP_LOG`, else the state directory."""
    return Path(os.environ.get("LAZY_MCP_LOG") or resolve_state_dir() / AUDIT_NAME)


def tools_path(log: Path | str | None = None) -> Path:
    """The noted tool names sit beside the log, so one override moves both."""
    return Path(log or audit_log_path()).with_name(TOOLS_NAME)


def read_tools(path: Path) -> dict[str, list[str]]:
    """server -> the tool names noted for it. A missing or damaged file is no names: it is only a cache."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="a cache: the next listing writes it again"
        return {}
    servers = data.get("servers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        return {}
    return {name: [str(tool) for tool in tools] for name, tools in servers.items() if isinstance(tools, list)}


def remember_tools(path: Path, server: str, names: list[str]) -> None:
    """Note one server's tool names, writing only when they changed. Never fails the listing that calls it."""
    known = read_tools(path)
    tools = sorted({name for name in names if name})
    if known.get(server) == tools:
        return
    known[server] = tools
    try:
        write_private_text(Path(path), json.dumps({"schema_version": 1, "servers": known}, indent=1) + "\n")
    except OSError:  # nexgen: allow reason="an unwritable state directory must never fail the tool listing"
        pass


def _event(line: str) -> dict[str, Any] | None:
    """One log line as a record with a date, or None for a line that is not one."""
    try:
        event = json.loads(line)
    except ValueError:  # nexgen: allow reason="a torn line from two gateways writing at once is not an event"
        return None
    if not isinstance(event, dict) or not isinstance(event.get("ts"), str) or len(event["ts"]) < 10:
        return None
    return event


def read_usage(path: Path) -> tuple[str | None, dict[str, dict[str, Any]]]:
    """(day of the oldest line, server -> calls, loads, last day called, tools named). No log: (None, {}).

    A log that exists and cannot be read raises: "never used" must not be what an unreadable file says.
    """
    since: str | None = None
    usage: dict[str, dict[str, Any]] = {}
    if not Path(path).exists():
        return since, usage
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            event = _event(line)
            if event is None:
                continue
            day = event["ts"][:10]
            since = day if since is None or day < since else since
            row = usage.setdefault(str(event.get("server")), {"calls": 0, "loads": 0, "last_used": None, "tools": set()})
            action = event.get("action")
            if action == "call":
                row["calls"] += 1
                row["last_used"] = max(row["last_used"] or day, day)
            elif action == "load":
                row["loads"] += 1
            if action in _NAMES_A_TOOL and event.get("tool"):
                row["tools"].add(str(event["tool"]))
    return since, usage
