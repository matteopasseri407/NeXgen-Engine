"""The Vault MCP transport only trusts hosts that can reach its bound address."""

from __future__ import annotations

import asyncio
import socket
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from mcp.server.transport_security import TransportSecurityMiddleware  # noqa: E402
from starlette.requests import Request  # noqa: E402
from vault_mcp_server.config import Settings  # noqa: E402
from vault_mcp_server.security import _build_transport_security  # noqa: E402


def _settings(tmp_path: Path, monkeypatch, *, host: str, origins: str = "") -> Settings:
    monkeypatch.setenv("VAULT_ROOT", str(tmp_path))
    monkeypatch.setenv("MCP_HOST", host)
    monkeypatch.setenv("ALLOWED_ORIGINS", origins)
    return Settings.from_env()


def _request_status(settings: Settings, host: str, origin: str | None = None) -> int:
    headers = [(b"host", host.encode())]
    if origin:
        headers.append((b"origin", origin.encode()))
    request = Request({"type": "http", "headers": headers})
    response = asyncio.run(TransportSecurityMiddleware(_build_transport_security(settings)).validate_request(request))
    return response.status_code if response else 200


def _no_reverse_dns(address: str) -> tuple[str, list[str], list[str]]:
    raise socket.herror(f"no reverse record for {address}")


def test_bound_address_is_allowed_without_allowing_every_host(tmp_path, monkeypatch):
    monkeypatch.setattr(socket, "gethostbyaddr", _no_reverse_dns)
    settings = _settings(tmp_path, monkeypatch, host="192.0.2.10")

    security = _build_transport_security(settings)

    assert "192.0.2.10:*" in security.allowed_hosts
    assert "http://192.0.2.10:*" in security.allowed_origins
    assert "attacker.example:*" not in security.allowed_hosts
    assert "0.0.0.0:*" not in security.allowed_hosts
    assert _request_status(settings, "192.0.2.10:45678") == 200
    assert _request_status(settings, "attacker.example:45678") == 421


def test_wildcard_bind_does_not_add_a_wildcard_host(tmp_path, monkeypatch):
    settings = _settings(tmp_path, monkeypatch, host="0.0.0.0")

    security = _build_transport_security(settings)

    assert "0.0.0.0:*" not in security.allowed_hosts
    assert "*" not in security.allowed_hosts


def test_explicit_allowed_origins_are_kept_in_addition_to_bound_address(tmp_path, monkeypatch):
    monkeypatch.setattr(socket, "gethostbyaddr", _no_reverse_dns)
    settings = _settings(
        tmp_path,
        monkeypatch,
        host="192.0.2.10",
        origins="https://vault.example.test",
    )

    security = _build_transport_security(settings)

    assert "192.0.2.10:*" in security.allowed_hosts
    assert "vault.example.test" in security.allowed_hosts
    assert "https://vault.example.test" in security.allowed_origins
    assert _request_status(settings, "192.0.2.10:45678", "https://vault.example.test") == 200


def test_resolved_bound_address_name_is_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(
        socket,
        "gethostbyaddr",
        lambda address: ("vault-node.tailnet.ts.net", [], [address]),
    )
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda hostname, port, type: [(socket.AF_INET, type, 6, "", ("192.0.2.10", 0))],
    )
    settings = _settings(tmp_path, monkeypatch, host="192.0.2.10")

    security = _build_transport_security(settings)

    assert "vault-node.tailnet.ts.net:*" in security.allowed_hosts
    assert "http://vault-node.tailnet.ts.net:*" in security.allowed_origins


def test_reverse_name_that_resolves_elsewhere_is_not_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(
        socket,
        "gethostbyaddr",
        lambda address: ("unrelated.example.test", [], [address]),
    )
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda hostname, port, type: [(socket.AF_INET, type, 6, "", ("192.0.2.20", 0))],
    )
    settings = _settings(tmp_path, monkeypatch, host="192.0.2.10")

    security = _build_transport_security(settings)

    assert "unrelated.example.test:*" not in security.allowed_hosts
