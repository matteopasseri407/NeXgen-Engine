"""One read-only stdio MCP server for lazy-mcp integration tests."""
from __future__ import annotations

import json
import sys

TOOLS = [{"name": "read_thing", "description": "reads a value", "inputSchema": {"type": "object", "properties": {}}}]

for line in sys.stdin:
    request = json.loads(line)
    method, request_id = request.get("method"), request.get("id")
    if method in {"notifications/initialized", "ping"}:
        continue
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": "fixture", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = {"content": [{"type": "text", "text": "value:42"}]}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": request_id,
                          "error": {"code": -32601, "message": "method not found"}}), flush=True)
        continue
    if request_id is not None:
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}), flush=True)
