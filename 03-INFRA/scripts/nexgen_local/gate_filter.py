"""The read-only window on an MCP server that the local gate gives a model.

One job: sit between a local model's tool loop and one stdio MCP server, show only the
tools the declaration allows, and refuse a call to any other one before it reaches the
server. It is the engine's copy of the filter the Strata bridge uses
(`%LOCALAPPDATA%\\Strata\\nexgen-bridge\\mcp_filter.py`): a local model has no person
approving its calls, so the list of tools it can see is the only thing standing between
it and a write. An allow list is the rule here: a server with no names shows nothing.

Adapted from Strata's NeXgen bridge filter. Copyright (c) 2026 Niko1221 and the Strata contributors.
The MIT permission notice is included in the repository's CREDITS.md.

    python gate_filter.py --allow a,b --stdio <command> [args...]

Each JSON-RPC line on stdin is forwarded, each answer comes back one per line on stdout.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading

#: It runs as a child of the gate and starts the real server itself: no console window, ever.
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def use_utf8() -> None:
    """Speak UTF-8 on every stream, whatever code page the gate started it with.

    It forwards another program's JSON-RPC both ways, and a piped stream on Windows
    is the machine's code page: a tool result carrying one character outside it (an
    emoji of a fetched page) killed the writer and the gate waited forever for an
    answer that never came. The MCP front ends keep the same rule for the same
    reason (`agent-universal-layer/mcp/mcp_stdio.py`): this runs as a standalone
    script, so it cannot count on the engine package being importable.
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):  # nexgen: allow reason="uno stream gia' chiuso o non riconfigurabile non deve impedire al filtro di rispondere: resta la codifica che aveva"
            continue


def parse_args(argv: list[str]) -> tuple[set[str] | None, set[str] | None, list[str]]:
    """The allow or deny set, then the rest of the command line."""
    allow = deny = None
    index = 0
    while index < len(argv):
        if argv[index] == "--allow":
            allow = {name.strip() for name in argv[index + 1].split(",") if name.strip()}
            index += 2
        elif argv[index] == "--deny":
            deny = {name.strip() for name in argv[index + 1].split(",") if name.strip()}
            index += 2
        else:
            break
    if allow is None and deny is None:
        sys.exit("gate_filter: give --allow or --deny")
    return allow, deny, argv[index:]


class Filter:
    """The tool list a model sees, and the check every call passes."""

    def __init__(self, allow: set[str] | None, deny: set[str] | None) -> None:
        self.allow, self.deny = allow, deny
        self.list_ids: set[object] = set()
        self.lock = threading.Lock()

    def visible(self, name: str) -> bool:
        if self.allow is not None:
            return name in self.allow
        return name not in (self.deny or set())

    def inbound(self, msg: dict) -> tuple[bool, dict | None]:
        """A client message: (forward?, immediate reply or None)."""
        method = msg.get("method")
        if method == "tools/list" and "id" in msg:
            with self.lock:
                self.list_ids.add(msg["id"])
        if method == "tools/call":
            name = (msg.get("params") or {}).get("name", "")
            if not self.visible(name):
                return False, {"jsonrpc": "2.0", "id": msg.get("id"),
                               "error": {"code": -32601, "message": f"tool {name!r} is not available here"}}
        return True, None

    def outbound(self, msg: dict) -> dict:
        """A server message: an answer to tools/list loses the tools that are not allowed."""
        if "id" in msg and isinstance(msg.get("result"), dict):
            with self.lock:
                hit = msg["id"] in self.list_ids
                self.list_ids.discard(msg["id"])
            if hit and isinstance(msg["result"].get("tools"), list):
                msg["result"]["tools"] = [tool for tool in msg["result"]["tools"] if self.visible(tool.get("name", ""))]
        return msg


out_lock = threading.Lock()


def emit(msg: dict) -> None:
    with out_lock:
        sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def run_stdio(flt: Filter, cmd: list[str]) -> None:
    """Forward stdin to the server, its answers back, until either side ends."""
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
                             text=True, encoding="utf-8", creationflags=NO_WINDOW)

    def pump_out() -> None:
        for line in child.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                emit(flt.outbound(json.loads(line)))
            except ValueError:  # nexgen: allow reason="a line from the server that is not JSON is not ours to answer"
                continue
        os._exit(0)  # the server is gone: nothing left to forward to

    threading.Thread(target=pump_out, daemon=True).start()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:  # nexgen: allow reason="a line from the client that is not JSON is not ours to forward"
            continue
        forward, reply = flt.inbound(msg)
        if reply:
            emit(reply)
        if forward:
            child.stdin.write(json.dumps(msg) + "\n")
            child.stdin.flush()
    child.terminate()


def main() -> None:
    use_utf8()
    allow, deny, rest = parse_args(sys.argv[1:])
    if rest[:1] != ["--stdio"] or len(rest) < 2:
        sys.exit("gate_filter: give --stdio <command...>")
    run_stdio(Filter(allow, deny), rest[1:])


if __name__ == "__main__":
    main()
