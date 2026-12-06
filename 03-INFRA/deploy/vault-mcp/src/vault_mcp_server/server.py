from __future__ import annotations

import functools
import json
import sys
import urllib.request
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlencode, urlparse

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from . import __version__
from .access import AccessPolicy
from .buildinfo import engine_commit
from .clients import LEGACY_CLIENT, ClientRegistry, ClientsFileError, Identity, sanitize_agent_label, serving
from .config import Settings
from .note_ref import resolve_note_ref
from .spaces import SpacesFileError
from .vault import VaultService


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
                known_spaces=lambda: policy.space_map().names,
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
            await response(scope, receive, send)
            return

        client = LEGACY_CLIENT
        if self.registry.enforcing or self.settings.vault_token:
            rejection = self._authenticate(headers)
            if isinstance(rejection, JSONResponse):
                await rejection(scope, receive, send)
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
        except (ClientsFileError, SpacesFileError) as exc:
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


def _call_semantic(settings: Settings, query: str, limit: int) -> dict[str, Any]:
    base = (settings.semantic_url or "").rstrip("/")
    url = f"{base}/search?{urlencode({'q': query, 'k': limit})}"
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


SEMANTIC_HIT_KEYS = ("path", "title", "score", "snippet")


def _filter_semantic(data: Any, allowed: Any, limit: int) -> dict[str, Any]:
    """The sidecar's answer reduced to the hits `allowed` accepts, and to nothing else of its own.

    The sidecar indexes the whole vault and knows nothing of spaces. A hit counts only if it names a path
    the client may read; the answer is rebuilt from the query and those hits, so a total, a count or a
    field the sidecar adds cannot carry a note the client may not see. An answer of an unexpected shape
    is refused rather than passed through.
    """
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        return {"error": "semantic_unavailable", "detail": "unexpected answer from the semantic sidecar"}
    hits = [
        {key: hit[key] for key in SEMANTIC_HIT_KEYS if key in hit}
        for hit in data["results"]
        if isinstance(hit, dict) and isinstance(hit.get("path"), str) and allowed(hit["path"])
    ]
    return {"query": data.get("query"), "results": hits[:limit]}


def _note_ref_for_tool(**given: str | None) -> str:
    """The reference the caller meant, or a `ToolError` the model can read and act on.

    `resolve_note_ref` raises `ValueError` so it stays testable without the
    MCP runtime, but the SDK answers any other exception with a bare
    "Error executing tool <name>": the diagnostic reaches the model only as
    the SDK's `ToolError`.
    """
    try:
        return resolve_note_ref(**given)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def _tool_errors(tool):
    """Answer a vault failure as a `ToolError` the model can read and act on.

    Every message `vault.py` raises already carries the reason and the next
    step, and it must stay free of the MCP runtime to be testable on its own.
    The SDK turns any other exception into the bare "Error executing tool
    <name>", so without this wrapper the model reads a failure it cannot
    diagnose and pays for a blind retry; a `ToolError`'s text is what it
    gets instead.
    """

    @functools.wraps(tool)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return tool(*args, **kwargs)
        except ToolError:
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


def create_server(settings: Settings) -> tuple[MCPServer, VaultService]:
    vault = VaultService(settings)
    server_name = "markdown-vault-git-backed" if settings.write_enabled else "markdown-vault-readonly"
    instructions = (
        "Git-backed MCP server for Markdown vaults. "
        "Use get_start_here first, then search_notes/read_note/list_related. "
        "Write tools are enabled for trusted clients only. "
        "Use create_note for new notes, append_note for additive updates, update_note with expected_hash "
        "for replacing whole notes, and update_section with a per-section hash (from read_note's `sections`) "
        "for surgical single-section edits. Every write is committed to Git and returns an advisory "
        "`unresolved_links` list (wikilinks in what you just wrote that resolve to nothing — fix typos "
        "immediately; a deliberate forward link is fine). map_overview gives a token-bounded structural "
        "map (broken links, orphans, hubs) to orient on broad tasks."
        if settings.write_enabled
        else (
            "Read-only MCP server for Markdown vaults. "
            "Use get_start_here first, then search_notes/read_note/list_related. "
            "Never assume write access."
        )
    )
    # SDK 2.x: the constructor keeps identity only. Transport configuration
    # (path, stateless/json mode, DNS-rebinding allowlist) moved onto
    # streamable_http_app() — see build_streamable_http_app() below. Assigning
    # mcp.settings.streamable_http_path here would now raise ValueError.
    mcp = MCPServer(
        name=server_name,
        instructions=instructions,
        version=__version__,
    )

    # Tool annotations are advisory metadata (MCP spec): they let a caller
    # decide between read and write tools without opening each schema.
    # Advisory, not a security boundary — the real boundary is that write
    # tools only exist when VAULT_WRITE_ENABLED=true, and 99-SECRETS is
    # refused at the write path and excluded from the read index.
    READ_ONLY = ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )
    MUTATING = ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    )

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def get_start_here() -> dict[str, Any]:
        """Return the vault entry note, usually 00-START-HERE.md."""

        return vault.get_start_here()

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def read_note(
        note_ref: str | None = None,
        path: str | None = None,
        note_path: str | None = None,
        relative_path: str | None = None,
        max_chars: int | None = None,
        section: str | None = None,
    ) -> dict[str, Any]:
        """Read a note by relative path, filename, or unique stem.

        Provide `note_ref`, or one or more aliases carrying the same value
        (`path`, `note_path`, `relative_path`).

        One call returns at most 40000 characters of text by default
        (`max_chars` overrides that budget). When the note is longer the
        result says so in `content_truncated` and lists every section with its
        `content_hash`; pass `section` (an ATX heading such as "## Deploy") to
        read only that section, with the hash update_section expects.
        """
        return vault.read_note(
            _note_ref_for_tool(note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path),
            max_chars=max_chars,
            section=section,
        )

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def search_notes(query: str, limit: int = 10) -> dict[str, Any]:
        """Search note titles, paths, tags, and body text."""

        return vault.search_notes(query=query, limit=limit)

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def list_related(
        note_ref: str | None = None,
        path: str | None = None,
        note_path: str | None = None,
        relative_path: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """List outgoing links, backlinks, and tag-based related notes. Takes the same reference names as read_note, and the heading as `section_heading` or, as read_note names it, `section`."""

        return vault.list_related(
            note_ref=_note_ref_for_tool(note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path),
            limit=limit,
        )

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def map_overview() -> dict[str, Any]:
        """Token-bounded structural overview of the vault: note/link counts, top hub notes, first broken wikilinks (with relocation hints) and first orphan notes. Use it to orient before broad tasks — the computed map complements get_start_here's curated door. Read-only."""

        return vault.map_overview()

    @mcp.tool(annotations=READ_ONLY)
    @_tool_errors
    def recent_activity(limit: int = 15) -> dict[str, Any]:
        """List recently changed notes (path, title, last-change date, and commit message when available). Use to resume context: what was touched recently in the vault."""

        return vault.recent_activity(limit=limit)

    if settings.semantic_enabled and settings.semantic_url:

        @mcp.tool(annotations=READ_ONLY)
        @_tool_errors
        def semantic_search(query: str, limit: int = 5) -> dict[str, Any]:
            """Search the vault by meaning/concept (hybrid semantic + keyword), powered by the embedding sidecar. Use when search_notes misses or you do not know the exact words."""
            capped = max(1, min(limit, settings.semantic_max_limit))
            allowed = vault.read_filter()
            # A restricted client asks for more hits than it needs: some of the top ones may be
            # notes it cannot see, and dropping them must not leave it short.
            fetch = capped if allowed is None else min(capped * 4, 4 * settings.semantic_max_limit)
            try:
                data = _call_semantic(settings, query, fetch)
            except Exception as exc:  # sidecar down -> never break the MCP itself
                return {"error": "semantic_unavailable", "detail": repr(exc)}
            if allowed is not None:
                data = _filter_semantic(data, allowed, capped)
            # if this instance has a path whitelist, filter results through it
            prefixes = settings.include_path_prefixes
            if prefixes and isinstance(data, dict) and isinstance(data.get("results"), list):
                data["results"] = [
                    r for r in data["results"]
                    if any(str(r.get("path", "")).startswith(p) for p in prefixes)
                ]
            return data

    if settings.write_enabled:

        @mcp.tool(annotations=MUTATING)
        @_tool_errors
        def create_note(
            content: str,
            note_path: str | None = None,
            note_ref: str | None = None,
            path: str | None = None,
            relative_path: str | None = None,
            message: str = "",
        ) -> dict[str, Any]:
            """Create a new Markdown note and commit it to Git. Refuses to overwrite existing notes. Takes the note's relative path under `note_path` or the same names as read_note."""

            return vault.create_note(
                note_path=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                message=message,
            )

        @mcp.tool(annotations=MUTATING)
        @_tool_errors
        def append_note(
            content: str,
            note_path: str | None = None,
            note_ref: str | None = None,
            path: str | None = None,
            relative_path: str | None = None,
            message: str = "",
        ) -> dict[str, Any]:
            """Append Markdown content to a note, or create it if missing, then commit it to Git. Takes the note under `note_path` or the same names as read_note."""

            return vault.append_note(
                note_path=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                message=message,
            )

        @mcp.tool(annotations=MUTATING)
        @_tool_errors
        def update_note(
            content: str,
            expected_hash: str,
            note_ref: str | None = None,
            path: str | None = None,
            note_path: str | None = None,
            relative_path: str | None = None,
            message: str = "",
        ) -> dict[str, Any]:
            """Replace an existing note only when expected_hash matches the current full content hash. Takes the same reference names as read_note, and the heading as `section_heading` or, as read_note names it, `section`."""

            return vault.update_note(
                note_ref=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                expected_hash=expected_hash,
                message=message,
            )

        @mcp.tool(annotations=MUTATING)
        @_tool_errors
        def update_section(
            content: str,
            expected_hash: str,
            section_heading: str | None = None,
            section: str | None = None,
            note_ref: str | None = None,
            path: str | None = None,
            note_path: str | None = None,
            relative_path: str | None = None,
            message: str = "",
        ) -> dict[str, Any]:
            """Replace ONE section of a note (its ATX heading plus body and subsections) when expected_hash matches that section's current hash from read_note's `sections`. Prefer this over update_note for surgical edits: smaller diffs, and concurrent edits to other sections stay valid. Takes the same reference names as read_note, and the heading as `section_heading` or, as read_note names it, `section`."""

            return vault.update_section(
                note_ref=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                section_heading=_section_for_tool(section_heading, section),
                content=content,
                expected_hash=expected_hash,
                message=message,
            )

    return mcp, vault


def _section_for_tool(section_heading: str | None, section: str | None) -> str:
    """`update_section` takes the heading under read_note's name too.

    read_note calls it `section` and update_section `section_heading`, and a model
    that has just read a section reuses the name it saw: that call used to fail
    validation (seen in practice). Both name the same thing; two different values
    are refused rather than guessed between.
    """
    if section_heading and section and section_heading != section:
        raise ValueError("section_heading and section name different sections: pass one")
    heading = section_heading or section
    if not heading:
        raise ValueError("update_section needs the section's heading: pass section_heading (or section)")
    return heading


def _health_body() -> dict[str, Any]:
    """Liveness only, and the one identity a deployment is measured by.

    No vault walk here: walking it on every scrape is both a cost and an
    unauthenticated disclosure. Orchestrators need up/down, so that is what the
    route answers, plus the short engine commit the image was built from: the
    doctor compares that with the engine checkout that describes the deployment,
    and nothing else about the server is published.
    """
    body: dict[str, Any] = {"status": "ok", "version": __version__}
    commit = engine_commit()
    if commit:
        body["engine_commit"] = commit
    return body


def create_app() -> Any:
    settings = Settings.from_env()
    mcp, vault = create_server(settings)
    # Built here, not on the first request, so a bad clients file stops the server at start.
    registry = ClientRegistry(
        settings.clients_file,
        known_spaces=lambda: vault.space_names(),
        legacy_token=settings.vault_token,
        allow_legacy_token=settings.allow_legacy_token,
    )

    async def homepage(_: Request) -> JSONResponse:
        # Liveness only: never disclose the absolute vault path or index
        # statistics on an unauthenticated surface.
        return JSONResponse(
            {
                "name": "markdown-vault-git-backed" if settings.write_enabled else "markdown-vault-readonly",
                "version": __version__,
                "transport": "streamable-http",
                "mcp_path": settings.mcp_path,
                "health_path": settings.health_path,
                "read_only": not settings.write_enabled,
                "write_enabled": settings.write_enabled,
                "authentication": "bearer" if (settings.vault_token or settings.clients_file) else "none",
            }
        )

    async def health(_: Request) -> JSONResponse:
        return JSONResponse(_health_body())

    @asynccontextmanager
    async def lifespan(_: Starlette):
        async with mcp.session_manager.run():
            yield

    # SDK 2.x: transport keywords are passed where the ASGI app is built, not
    # to the constructor. They must be supplied here or the mount silently
    # falls back to the SDK defaults (path /mcp, stateful, SSE responses, and
    # an auto DNS-rebinding allowlist that rejects our real hostname).
    mcp_app = mcp.streamable_http_app(
        streamable_http_path=settings.mcp_path,
        stateless_http=settings.stateless_http,
        json_response=settings.json_response,
        transport_security=_build_transport_security(settings),
    )

    routes = [Route("/", endpoint=homepage), Route(settings.health_path, endpoint=health), Mount("/", app=mcp_app)]
    app: Any = Starlette(routes=routes, lifespan=lifespan)
    app = McpSecurityMiddleware(app, settings, registry)

    if settings.allowed_origins:
        app = CORSMiddleware(
            app,
            allow_origins=list(settings.allowed_origins),
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            # 2026-07-28 requires Mcp-Method and Mcp-Name on every Streamable
            # HTTP POST, and MCP-Protocol-Version must match the body's _meta.
            # Mcp-Session-Id stays allowed: it is retired by the new revision
            # but still sent by clients on the revisions this server keeps
            # serving, and dropping it would break them from a browser origin.
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Accept",
                "X-Vault-Token",
                "X-Vault-Agent",
                "MCP-Protocol-Version",
                "Mcp-Method",
                "Mcp-Name",
                "Mcp-Session-Id",
            ],
            expose_headers=["Mcp-Session-Id"],
        )

    return app


def main() -> None:
    try:
        _serve()
    except (ValueError, ClientsFileError, SpacesFileError) as exc:
        # A configuration the server cannot trust (a malformed spaces or clients file among them) stops
        # it here with the reason, never opens it.
        print(f"ERROR: the server did not start: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def _serve() -> None:
    settings = Settings.from_env()
    if not settings.vault_token and settings.clients_file is None:
        # The bearer check is skipped entirely without a token: say so loudly
        # instead of serving an open vault quietly. Compose requires the
        # token; this path is bare-metal runs without one.
        print(
            "WARNING: VAULT_TOKEN is unset -- this server accepts unauthenticated "
            "requests. Set VAULT_TOKEN unless this is a loopback dev instance.",
            file=sys.stderr,
        )
    uvicorn.run(
        create_app(),
        host=settings.host,
        port=settings.port,
        log_level="info",
        proxy_headers=True,
        # Only trust forwarding headers from the local host. "*" would let
        # any direct client spoof X-Forwarded-Host/Proto (log poisoning and
        # origin-layer confusion); same-host proxies still work.
        forwarded_allow_ips="127.0.0.1",
    )
