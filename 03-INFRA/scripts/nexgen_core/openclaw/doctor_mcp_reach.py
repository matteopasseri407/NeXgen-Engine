"""Whether the HTTP MCP servers OpenClaw mounts answer at the URL it holds.

One job: for every HTTP connector in `openclaw.json`, send the JSON-RPC
`initialize` a client sends, to the URL and with the bearer the gateway's own
environment resolves, and say what came back. A server publishes its endpoint
on `/mcp-<token>`; a connector left on the bare `/mcp` answers 404 on every
call, and nothing else in the engine noticed, because the renderer writes the
value it is given and the doctor only looked for cleartext secrets.

Two consequences are part of the design. The HTTP client is a parameter, so a
test never opens a socket. And nothing here prints a token: every URL in a
message is cut from `/mcp-` on, and a network error's own text is not echoed,
because it can carry the URL.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

from nexgen_core.i18n import t
from nexgen_core.mcp_render.openclaw import is_engine_bridge
from nexgen_core.report import CheckOutcome, Severity

CHECK_ID = "openclaw.mcp_urls"
TIMEOUT_SECONDS = 5.0

#: What a probe sends: the first call of the MCP handshake, and nothing after it.
INITIALIZE: dict[str, Any] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "nexgen-doctor", "version": "1"},
    },
}

#: `(url, payload, headers) -> HTTP status`. A test hands in its own; a probe the
#: client cannot answer raises `OSError`, which `check_mcp_urls` turns into a warning.
Post = Callable[[str, dict[str, Any], Mapping[str, str]], int]

_REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_MCP_MARKER = "/mcp-"

#: The one action a person can take when the URL is the problem, in the source language.
_FIX = (
    "Take the path the server publishes, the one that starts with /mcp-, from the gateway's environment "
    "file and rerun 'nexgen openclaw setup'."
)


def _resolve(value: str, env: Mapping[str, str]) -> str | None:
    """The string with every `${NAME}` replaced from the gateway's environment.

    None when a name is missing: the gateway itself cannot start that server,
    and probing half a URL would blame the wrong thing.
    """
    names = _REFERENCE.findall(value)
    if any(not env.get(name) for name in names):
        return None
    return _REFERENCE.sub(lambda match: env[match.group(1)], value)


def _bridge_parts(entry: dict[str, Any]) -> tuple[str, str]:
    """`(url reference, bearer variable)` from the stdio bridge's arguments."""
    args = [str(arg) for arg in entry.get("args") or []]
    return (args[1] if len(args) > 1 else ""), (args[2] if len(args) > 2 else "")


def _header_bearer(entry: dict[str, Any], env: Mapping[str, str]) -> str:
    """The token an `Authorization` header declares, resolved or empty."""
    headers = entry.get("headers") if isinstance(entry.get("headers"), dict) else {}
    raw = str(headers.get("Authorization") or "").strip()
    if not raw.lower().startswith("bearer "):
        return ""
    return _resolve(raw[len("bearer "):].strip(), env) or ""


def _target(entry: dict[str, Any], env: Mapping[str, str]) -> tuple[str, str] | None:
    """The resolved URL and bearer of one mounted HTTP server, or None for any other entry."""
    if is_engine_bridge(entry):
        raw_url, token_env = _bridge_parts(entry)
        token = env.get(token_env, "") if token_env else ""
    elif entry.get("url"):
        raw_url = str(entry["url"])
        token = _header_bearer(entry, env)
    else:
        return None
    url = _resolve(raw_url, env)
    if not url:
        return None
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return url, token


def _mask(url: str) -> str:
    """The URL a person may read: credentials, query and everything after `/mcp-` gone."""
    parts = urlsplit(url)
    path = parts.path
    marker = path.find(_MCP_MARKER)
    if marker >= 0:
        path = path[: marker + len(_MCP_MARKER)] + "***"
    host = parts.hostname or ""
    netloc = f"{host}:{parts.port}" if parts.port else host
    return f"{parts.scheme}://{netloc}{path}"


def _headers(token: str) -> dict[str, str]:
    """The headers an MCP `initialize` needs; the bearer only when one is declared."""
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _post(url: str, payload: dict[str, Any], headers: Mapping[str, str]) -> int:
    """The probe's only network call: a 4xx or 5xx is an answer, not an exception."""
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST", headers=dict(headers),
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - URL from configuration
            return int(response.status)
    except urllib.error.HTTPError as error:
        return int(error.code)


def _answered(name: str, url: str, status: int) -> CheckOutcome:
    """The outcome for a server that answered, by what the answer says about the URL."""
    detail = f"POST {_mask(url)} -> {status}"
    if 200 <= status < 300:
        return CheckOutcome(
            id=CHECK_ID, severity=Severity.OK,
            message=t("URL of server {server} is correct: the server answers.", server=name), detail=detail,
        )
    if status == 404:
        return CheckOutcome(
            id=CHECK_ID, severity=Severity.BROKEN,
            message=t("URL of server {server} is wrong: the server answers 404", server=name),
            action=t(_FIX), detail=detail,
        )
    return CheckOutcome(
        id=CHECK_ID, severity=Severity.WARN,
        message=t("URL of server {server} answered {status}: that is not an MCP server's answer.",
                  server=name, status=status),
        action=t(_FIX), detail=detail,
    )


def _unreachable(name: str, url: str) -> CheckOutcome:
    """The outcome for a server that did not answer at all: a warning, not a failure."""
    return CheckOutcome(
        id=CHECK_ID, severity=Severity.WARN,
        message=t("URL of server {server} is unreachable: the server did not answer.", server=name),
        action=t("Check that the server is running and reachable from this machine."),
        detail=f"POST {_mask(url)}: no answer",
    )


def check_mcp_urls(
    config: dict[str, Any],
    env: Mapping[str, str],
    post: Post | None = None,
) -> list[CheckOutcome]:
    """One outcome per mounted HTTP server: a 404 is a failure, silence a warning.

    Entries that are not HTTP, and HTTP ones whose URL needs a variable this
    environment lacks, are left alone: there is nothing to probe there, and a
    line about them would be a guess.
    """
    mcp = config.get("mcp") if isinstance(config.get("mcp"), dict) else {}
    servers = mcp.get("servers") if isinstance(mcp.get("servers"), dict) else {}
    client = post or _post
    outcomes: list[CheckOutcome] = []
    for name, entry in sorted(servers.items()):
        if not isinstance(entry, dict):
            continue
        target = _target(entry, env)
        if target is None:
            continue
        url, token = target
        try:
            status = client(url, INITIALIZE, _headers(token))
        except (OSError, ValueError):  # nexgen: allow reason="a server that does not answer is the warning this check reports, never a crash"
            outcomes.append(_unreachable(str(name), url))
            continue
        outcomes.append(_answered(str(name), url, status))
    return outcomes
