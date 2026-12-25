"""The MCP servers a gated model may use, started behind the read-only filter.

One job: turn a model's `gate.tools` declaration into OpenAI tool definitions and run
the calls the model asks for. Every server is started through `gate_filter`, which shows
only the tools its `allow` names; a server that fails to start is recorded and the chat
goes on without it. The sessions live as long as the gate and are closed with it.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from nexgen_local.models_config import GateToolServer
from nexgen_core.i18n import t

if TYPE_CHECKING:  # the MCP SDK is imported when a server is really started, never for `--help`
    from nexgen_core.mcp_stdio import StdioSession

#: The filter beside this file, run by the same interpreter as the gate.
FILTER = Path(__file__).with_name("gate_filter.py")
LIST_TIMEOUT = 60.0
CALL_TIMEOUT = 120.0


class McpTools:
    """The tools of one gated model: one session per server, one catalogue of every exposed name."""

    def __init__(self, servers: tuple[GateToolServer, ...]) -> None:
        self.servers = servers
        self._lock = threading.Lock()
        self._sessions: dict[str, "StdioSession"] = {}
        self._catalog: dict[str, tuple[str, str]] = {}
        self._definitions: list[dict] = []
        self._problems: list[str] = []
        self._started = False

    def problems(self) -> list[str]:
        """What could not be started or listed, one line each; empty when every server is up."""
        return list(self._problems)

    @staticmethod
    def _filtered(server: GateToolServer) -> list[str]:
        """The command the gate really starts: the filter, with the allow list, in front of the server."""
        return [sys.executable, str(FILTER), "--allow", ",".join(server.allow), "--stdio", *server.command]

    def _start_one(self, server: GateToolServer) -> None:
        from nexgen_core.mcp_stdio import StdioSession, leaf  # mcp_stdio pulls the MCP SDK and asyncio

        if not server.allow:
            self._problems.append(t("{name}: no tool is allowed, so none is shown", name=server.name))
            return
        session = StdioSession(self._filtered(server), env={**os.environ, **dict(server.env)})
        try:
            listed = session.call("tools/list", {}, LIST_TIMEOUT)
        except Exception as exc:  # nexgen: allow reason="a tool server that cannot start is recorded and the chat goes on without it"
            session.close()
            self._problems.append(f"{server.name}: {leaf(exc)}")
            return
        self._sessions[server.name] = session
        for tool in listed.get("tools") or []:
            name = str(tool.get("name", ""))
            if not name:
                continue
            exposed = f"{server.name}__{name}"
            self._catalog[exposed] = (server.name, name)
            self._definitions.append({
                "type": "function",
                "function": {
                    "name": exposed,
                    "description": str(tool.get("description") or f"{name} on {server.name}"),
                    "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                },
            })

    def ensure_started(self) -> None:
        """Start every server once; later calls reuse the sessions."""
        with self._lock:
            if self._started:
                return
            for server in self.servers:
                self._start_one(server)
            self._started = True

    def definitions(self) -> list[dict]:
        """The OpenAI tool definitions of everything the filter let through."""
        self.ensure_started()
        return list(self._definitions)

    def call(self, name: str, arguments: object) -> str:
        """Run one tool call and hand back its text; a failure is text for the model, never an exception."""
        from nexgen_core.mcp_stdio import leaf

        self.ensure_started()
        found = self._catalog.get(name)
        if found is None:
            return json.dumps({"error": f"unknown tool {name!r}"})
        server, tool = found
        try:
            result = self._sessions[server].call(
                "tools/call", {"name": tool, "arguments": arguments if isinstance(arguments, dict) else {}}, CALL_TIMEOUT)
        except Exception as exc:  # nexgen: allow reason="the model reads the failure as text and still answers the turn"
            return json.dumps({"error": str(leaf(exc))})
        text = "\n".join(item.get("text", "") for item in result.get("content") or []
                         if isinstance(item, dict) and item.get("type") == "text")
        return text or json.dumps(result, ensure_ascii=False)

    def close(self) -> None:
        """End every server; a later request starts them again."""
        with self._lock:
            sessions, self._sessions = self._sessions, {}
            self._started = False
            self._catalog.clear()
            self._definitions.clear()
        for session in sessions.values():
            session.close()
