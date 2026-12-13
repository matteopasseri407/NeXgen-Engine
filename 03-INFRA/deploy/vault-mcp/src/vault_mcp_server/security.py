from __future__ import annotations

import ipaddress
import socket
import sys
from typing import Any
from urllib.parse import urlparse

from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .access import AccessPolicy
from .clients import LEGACY_CLIENT, ClientRegistry, ClientsFileError, Identity, sanitize_agent_label, serving
from .config import Settings
from .rooms import RoomsFileError

#: How much of a refused request's body is read before the refusal: past it the connection just closes.
_REFUSED_BODY_LIMIT = 1024 * 1024


def _bound_hostname(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str | None:
    """The reverse-DNS name of an address only when it resolves back to that address."""
    try:
        hostname = socket.gethostbyaddr(str(address))[0].rstrip(".").lower()
        resolved = {
            ipaddress.ip_address(result[4][0])
            for result in socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
        }
    except (OSError, ValueError):  # nexgen: allow reason="reverse DNS is optional; the bind IP remains allowed"
        return None
    return hostname if address in resolved else None


async def _refuse(response: JSONResponse, scope: dict[str, Any], receive: Any, send: Any) -> None:
    """Read the body, then answer: a connection closed with the body still coming is reset, and the
    caller sees a network error where the refusal should be."""
    read = 0
    while read <= _REFUSED_BODY_LIMIT:
        message = await receive()
        read += len(message.get("body", b""))
        if message["type"] != "http.request" or not message.get("more_body", False):
            break
    await response(scope, receive, send)


def _extract_token(headers: Headers) -> str:
    authorization = headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return headers.get("x-vault-token", "").strip()


def _build_transport_security(settings: Settings) -> TransportSecuritySettings:
    allowed_hosts = {
        "127.0.0.1:*",
        "localhost:*",
        "[::1]:*",
    }
    allowed_origins = {
        "http://127.0.0.1:*",
        "http://localhost:*",
        "http://[::1]:*",
    }

    configured_host = settings.host.strip().strip("[]")
    if configured_host:
        try:
            address = ipaddress.ip_address(configured_host)
        except ValueError:
            address = None
        if address is None or not address.is_unspecified:
            host = f"[{address}]" if isinstance(address, ipaddress.IPv6Address) else configured_host
            allowed_hosts.add(f"{host}:*")
            allowed_origins.update({f"http://{host}:*", f"https://{host}:*"})
            if address is not None and not address.is_loopback:
                hostname = _bound_hostname(address)
                if hostname:
                    allowed_hosts.add(f"{hostname}:*")
                    allowed_origins.update({f"http://{hostname}:*", f"https://{hostname}:*"})

    for origin in settings.allowed_origins:
        cleaned_origin = origin.strip()
        if not cleaned_origin:
            continue

        allowed_origins.add(cleaned_origin)
        parsed = urlparse(cleaned_origin)
        if parsed.netloc:
            allowed_hosts.add(parsed.netloc)
            if ":" not in parsed.netloc:
                allowed_hosts.add(f"{parsed.netloc}:*")

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=sorted(allowed_hosts),
        allowed_origins=sorted(allowed_origins),
    )


class McpSecurityMiddleware:
    def __init__(self, app: Any, settings: Settings, registry: ClientRegistry | None = None) -> None:
        self.app = app
        self.settings = settings
        if registry is None:
            policy = AccessPolicy(settings.vault_root, enforcing=settings.clients_file is not None)
            registry = ClientRegistry(
                settings.clients_file,
                known_rooms=lambda: policy.room_map().names,
                legacy_token=settings.vault_token,
                allow_legacy_token=settings.allow_legacy_token,
            )
        self.registry = registry

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not self._is_mcp_path(path):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin and not self._origin_allowed(origin, headers):
            response = JSONResponse(
                {"error": "origin_not_allowed", "detail": "Origin header is not allowed for this MCP endpoint."},
                status_code=403,
            )
            await _refuse(response, scope, receive, send)
            return

        client = LEGACY_CLIENT
        if self.registry.enforcing or self.settings.vault_token:
            rejection = self._authenticate(headers)
            if isinstance(rejection, JSONResponse):
                await _refuse(rejection, scope, receive, send)
                return
            client = rejection

        # The label is declared by the caller and verified by nobody: it is cleaned and cut, then it
        # goes into the commit as a note for the reader. The client id is the identity.
        identity = Identity(client, sanitize_agent_label(headers.get("x-vault-agent")))
        with serving(identity):
            await self.app(scope, receive, send)

    def _authenticate(self, headers: Headers) -> Any:
        """The client of the presented key, or the JSON response that refuses the request."""
        token = _extract_token(headers)
        try:
            client = self.registry.authenticate(token)
        except (ClientsFileError, RoomsFileError) as exc:
            # The detail names server files, so it goes to the operator's log, not to the caller.
            print(f"ERROR: cannot authenticate, the access files are unusable: {exc}", file=sys.stderr)
            return JSONResponse(
                {"error": "access_unavailable", "detail": "The server's access configuration is unusable; ask its operator."},
                status_code=503,
            )
        if client is None:
            return JSONResponse(
                {"error": "unauthorized", "detail": "Missing or invalid bearer token."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        return client

    def _is_mcp_path(self, path: str) -> bool:
        mcp_path = self.settings.mcp_path.rstrip("/") or "/"
        return path == mcp_path or path.startswith(f"{mcp_path}/")

    def _origin_allowed(self, origin: str, headers: Headers) -> bool:
        if origin in self.settings.allowed_origins:
            return True

        parsed = urlparse(origin)
        if not parsed.scheme or not parsed.netloc:
            return False

        # Mint expected origins from the Host header only. X-Forwarded-Host
        # is client-controlled input to any proxy that forwards it
        # unsanitized: letting it mint a matching origin would let a direct
        # client pass this layer by sending a matching Host+Origin pair
        # through such a proxy. Deployments behind a prefixing proxy declare
        # their public origin in ALLOWED_ORIGINS instead.
        host = headers.get("host", "")
        if not host:
            return False
        return origin in (f"https://{host}", f"http://{host}")
