#!/usr/bin/env python3
"""lazy_http.py — the Streamable HTTP wire of one lazy connection.

An HTTP lazy server is spoken to like a stdio one: one JSON-RPC request in, one reply out, bounded by the
deadline the handle declares. What differs is the wire and the session. A stateful server (spec 2025-11-25,
`mcp.supabase.com` among them) refuses every request until `initialize` has been answered, hands back a
`Mcp-Session-Id`, and expects that id on every later request; a stateless one sends none and needs no
handshake. This module owns that mechanics — the request as urllib builds it, the bounded read of a JSON or
SSE reply, the session header in both directions — and nothing about which servers exist, what an index is, or
when an idle connection is stopped: those stay with `lazy_server_handle`.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

SSE_ACCEPT = "application/json, text/event-stream"
USER_AGENT = "nexgen-lazy-mcp"
#: A notification carries no id and gets no JSON-RPC reply: these statuses all mean the server took it.
NOTIFY_STATUSES = (200, 202, 204)


class TransportError(RuntimeError):
    """A safe diagnostic, never the raw peer payload or exception message."""


def matching_reply(raw: bytes, rid: int) -> dict[str, Any] | None:
    """The reply to `rid` out of one frame, or None when the frame is a notification, a reverse request or
    another request's answer. A malformed frame is a transport error, never a silent skip."""
    try:
        reply = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise TransportError("invalid JSON response") from exc
    if not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0":
        raise TransportError("invalid JSON-RPC response")
    if "method" in reply or type(reply.get("id")) is not type(rid) or reply["id"] != rid:
        return None  # notification, reverse request, or reply to another request
    if ("result" in reply) == ("error" in reply):
        raise TransportError("response needs exactly one result or error")
    if not isinstance(reply.get("result", reply.get("error")), dict):
        raise TransportError("response result or error must be an object")
    return reply


def _auth_token(handle) -> str | None:
    """The bearer the manifest declares, or None when the entry needs no credential."""
    auth = handle.spec.get("auth") or {}
    auth_env = auth.get("env") if isinstance(auth, dict) else None
    if not auth_env:
        return None
    token = handle._credentials.declared(auth_env)
    if not token:
        raise TransportError(f"missing credential: {auth_env} is not set in this session's environment")
    return token


def build_request(handle, method: str, body: bytes) -> urllib.request.Request:
    """The request this handle sends now, current session header included. No URL, token or id in the error."""
    try:
        headers = {"Content-Type": "application/json", "Accept": SSE_ACCEPT, "User-Agent": USER_AGENT}
        if method != "initialize" and handle._http_session_id:
            headers["Mcp-Session-Id"] = handle._http_session_id
        req = urllib.request.Request(handle.spec["url"], data=body, headers=headers)
        token = _auth_token(handle)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        return req
    except TransportError:
        raise
    except Exception as exc:  # configuration boundary, URLs/headers stay private
        raise TransportError(f"invalid HTTP request ({type(exc).__name__})") from exc


def _adopt_session(handle, headers) -> None:
    """Keep the session the server named; a later response may rotate it."""
    value = headers.get("Mcp-Session-Id")
    value = value.strip() if isinstance(value, str) else ""
    if value:
        handle._http_session_id = value


def _expire_on_404(handle, exc: urllib.error.HTTPError, method: str) -> None:
    """A 404 on a request that carried the session means the server forgot it: the session is gone."""
    if exc.code == 404 and method != "initialize" and handle._http_session_id:
        handle._expire_http_session()


def _read_reply(resp, rid: int, limit: int, cancelled, deadline) -> dict[str, Any]:
    """The reply to `rid` out of a JSON body or an SSE stream, read until it arrives or the deadline ends."""
    sse = "text/event-stream" in resp.headers.get("Content-Type", "").lower()
    pending = bytearray()
    event: list[bytes] = []
    received = 0
    while not cancelled.is_set() and time.monotonic() < deadline:
        # read1 returns available bytes rather than waiting for
        # EOF or a full buffer on an open SSE connection.
        chunk = resp.read1(65536)
        received += len(chunk)
        if received > limit:
            raise TransportError("response exceeds output limit")
        pending.extend(chunk)
        if sse:
            while b"\n" in pending:
                line, _, rest = pending.partition(b"\n")
                pending = bytearray(rest)
                line = line.rstrip(b"\r")
                if line.startswith(b"data:"):
                    event.append(line[5:].lstrip(b" "))
                elif not line and event:
                    reply = matching_reply(b"\n".join(event), rid)
                    event.clear()
                    if reply is not None:
                        return reply
                if cancelled.is_set() or time.monotonic() >= deadline:
                    raise TransportError("RPC timeout; operation outcome may be unknown")
        if not chunk:
            if sse:
                if event:
                    reply = matching_reply(b"\n".join(event), rid)
                    if reply is not None:
                        return reply
                raise TransportError("HTTP stream closed before a matching response")
            reply = matching_reply(bytes(pending), rid)
            if reply is None:
                raise TransportError("HTTP response ID does not match request")
            return reply
    raise TransportError("RPC timeout; operation outcome may be unknown")


def request(handle, method: str, params: dict[str, Any], rid: int, timeout: float) -> dict[str, Any]:
    """One JSON-RPC request: the session goes out on the header and comes back from every reply."""
    try:
        payload = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}).encode()
        if method == "initialize":
            # A handshake opens a new session: a stale id must neither ride on it nor survive its failure.
            handle._http_session_id = None
        req = build_request(handle, method, payload)
    except TransportError as exc:
        return handle._error(str(exc))

    def exchange(cancelled, deadline):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                _adopt_session(handle, resp.headers)
                return _read_reply(resp, rid, handle._reply_limit(), cancelled, deadline)
        except urllib.error.HTTPError as exc:
            _expire_on_404(handle, exc, method)
            raise

    return handle._exchange(exchange, timeout, stdio=False)


def notify(handle, method: str, params: dict[str, Any], timeout: float) -> bool:
    """A notification has no id and no reply: 200, 202 or 204 all mean the server took it."""
    try:
        payload = json.dumps({"jsonrpc": "2.0", "method": method, "params": params}).encode()
        req = build_request(handle, method, payload)
    except TransportError as exc:  # nexgen: allow reason="a refused handshake is reported as False, and why is kept"
        handle.last_error = handle._error(str(exc))["error"]["message"]
        handle._transport_failed = True
        return False

    def exchange(cancelled, deadline):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if status not in NOTIFY_STATUSES:
                    raise TransportError(f"HTTP {status}")
                _adopt_session(handle, resp.headers)
                return {}  # the body of an accepted notification means nothing: never wait for it
        except urllib.error.HTTPError as exc:
            _expire_on_404(handle, exc, method)
            raise

    reply = handle._exchange(exchange, timeout, stdio=False)
    handle._transport_failed = "error" in reply  # every error here comes from `_exchange`, always a transport one
    return "error" not in reply
