"""Whether a connector accepts this computer's key.

One job: send one MCP `initialize` with the bearer key and read the status code, nothing else. A port that
answers says nothing about a wrong or revoked key. The key goes to the declared address only: no redirect is
followed and no proxy is used, and no message ever holds the key or the server's answer.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

ACCEPTED = "accepted"
REFUSED = "refused"
SILENT = "silent"

_HELLO = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "nexgen-doctor", "version": "1"},
}}).encode("ascii")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        """Never follow: the key would travel to an address nobody declared."""
        return None


def ask(url: str, key: str, timeout: float) -> tuple[str, int | None]:
    """(`accepted`, `refused` or `silent`, HTTP status or None when there was no HTTP answer)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        request = urllib.request.Request(url, data=_HELLO, method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream"})
        with opener.open(request, timeout=timeout) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except Exception:  # nexgen: allow reason="the error text may quote the request header: the outcome alone is kept"
        return SILENT, None
    if status in (401, 403):
        return REFUSED, status
    return (ACCEPTED if 200 <= status < 300 else SILENT), status


SEMANTIC_READY = "ready"
SEMANTIC_NOT_INSTALLED = "not installed"
SEMANTIC_BROKEN = "broken"


def semantic_index(url: str, key: str, timeout: float) -> tuple[str | None, str]:
    """How far a server's semantic search is, through its authenticated MCP tool, if it offers one.

    `SEMANTIC_NOT_INSTALLED` is a space whose owner did not install the optional add-on: a choice, not a
    fault. `SEMANTIC_BROKEN` is an add-on that is installed and whose index is missing, stale or cannot
    answer. `None` is a server that offers no semantic tool at all, so nothing can be said about it.
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    headers = {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    request_id = 0

    def post(method: str, params: dict | None = None) -> dict:
        nonlocal request_id
        request_id += 1
        payload = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}).encode()
        request = urllib.request.Request(url, data=payload, method="POST", headers=headers)
        with opener.open(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            content_type = response.headers.get("Content-Type", "")
            session_id = response.headers.get("Mcp-Session-Id")
        if session_id:
            headers["Mcp-Session-Id"] = session_id
        if "text/event-stream" in content_type:
            body = next((line[5:].strip() for line in reversed(body.splitlines()) if line.startswith("data:")), "{}")
        return json.loads(body) if body.strip() else {}

    try:
        post("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                             "clientInfo": {"name": "nexgen-doctor", "version": "1"}})
        tools = post("tools/list").get("result", {}).get("tools", [])
        if not any(tool.get("name") == "semantic_status" for tool in tools):
            return None, ""
        reply = post("tools/call", {"name": "semantic_status", "arguments": {}})
        result = reply.get("result") or {}
        status = result.get("structuredContent")
        if not isinstance(status, dict):
            for block in result.get("content", []):
                if block.get("type") == "text":
                    try:
                        status = json.loads(block.get("text", ""))
                    except ValueError:  # nexgen: allow reason="malformed text blocks are skipped while looking for a valid structured status"
                        continue
                    if isinstance(status, dict):
                        break
        if not isinstance(status, dict):
            return SEMANTIC_BROKEN, "the semantic status response is invalid"
        if status.get("error") == "semantic_unavailable":
            return SEMANTIC_NOT_INSTALLED, "not installed"
        if status.get("error"):  # installed, and its own health call failed: that is a fault
            return SEMANTIC_BROKEN, str(status["error"])[:80]
        ready = status.get("status") == "ok" and status.get("index_ready") is True and status.get("index_fresh") is True
        return (SEMANTIC_READY, "ready and current") if ready else (SEMANTIC_BROKEN, "missing or stale")
    except Exception:  # nexgen: allow reason="this diagnostic returns a short status and never the response body or key"
        return None, "the semantic index could not be checked"
