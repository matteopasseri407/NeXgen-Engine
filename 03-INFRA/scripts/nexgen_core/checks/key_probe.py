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
