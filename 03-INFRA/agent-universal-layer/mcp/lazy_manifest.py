#!/usr/bin/env python3
"""lazy_manifest.py — which servers this gateway serves, and each entry ready to spawn.

The gateway cannot index or forward anything before it answers one question: for the CLI it is
mounted in, which manifest entries route through it, and what each entry looks like once the
platform override, the inline templates and the declared credentials are applied. This module
answers exactly that. It reads and prepares entries; it never starts a process or calls a tool.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Callable

import lazy_env

#: A value that is a plain reference to one variable, and nothing else: only that spelling may reach a credential.
PURE_REFERENCE = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-)?\}$")


def machine_manifest(data: dict[str, Any], manifest_path: Path | None = None) -> dict[str, Any]:
    """The manifest this load must see: the servers on trial here, then this machine's own switches.

    Both are machine state read through the same engine package, and this is the order the renderer applies
    them in (`McpRenderer._manifest_servers`): trials first, then `mcp_state.apply_state_overrides`. The
    gateway used to apply only the trials, so a connector switched off on this machine left every generated
    CLI config and stayed in the index, where a call to it still reached the backend: one opt-out, two
    answers. The state helper annotates an entry and never deletes a name, so a declared server stays
    declared here too and a local choice is never read as a connector that no longer exists.

    The two sources fail apart: a broken trial file leaves the declaration as it is, but the machine's own
    switches are applied anyway. Returning early on a trials fault used to hand the gateway every connector
    the generated configs had already dropped, which is the same one-opt-out-two-answers bug in a rarer
    shape.
    """
    scripts = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    servers = dict(data.get("servers") or {})
    if manifest_path is not None:
        servers = _of_this_computer(servers, manifest_path)
    try:
        from nexgen_core import mcp_trials

        servers = mcp_trials.overlay(servers)
    except Exception as exc:  # noqa: BLE001 - a broken trial file must never take the gateway down
        print(f"[lazy-mcp] trials ignored ({type(exc).__name__})", file=sys.stderr)
    try:
        from nexgen_core.mcp_state import apply_state_overrides

        servers = apply_state_overrides(servers)
    except Exception as exc:  # noqa: BLE001 - the gateway must serve without the engine package
        print(f"[lazy-mcp] machine-local MCP state ignored ({type(exc).__name__})", file=sys.stderr)
    return {**data, "servers": servers}


def _of_this_computer(servers: dict[str, Any], manifest_path: Path) -> dict[str, Any]:
    """The spaces and the role of this computer (`spaces.yaml` beside the manifest), the renderer's own answer."""
    try:
        from nexgen_core.spaces import node as spaces_node

        return spaces_node.effective(servers, manifest_path)
    except Exception as exc:  # noqa: BLE001 - a broken registry must never take the gateway down
        print(f"[lazy-mcp] spaces registry ignored ({type(exc).__name__}); run 'nexgen doctor'", file=sys.stderr)
        return servers


def placement_module():
    """The engine's one placement rule (nexgen_core.mcp_placement), or None when the package is unreachable."""
    scripts = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    try:
        from nexgen_core import mcp_placement
    except ImportError as exc:
        print(f"[lazy-mcp] placement rule unavailable ({exc}); serving every lazy server", file=sys.stderr)
        return None
    return mcp_placement


def served_cli() -> str:
    """The CLI this gateway is mounted in, as the renderer told it (LAZY_MCP_CLI), or '' when it was not told."""
    return os.environ.get("LAZY_MCP_CLI", "").strip().lower()


def fold_server_name(name: str) -> str:
    """Compare server names ignoring case, edge whitespace, and '-' vs '_'."""
    return str(name or "").strip().lower().replace("_", "-")


def only_servers() -> list[str] | None:
    """Server names from LAZY_MCP_ONLY (stripped, non-empty, folded-deduped), or None when unset."""
    raw = os.environ.get("LAZY_MCP_ONLY")
    if raw is None:
        return None
    seen: dict[str, str] = {}
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        seen.setdefault(fold_server_name(token), token)
    return list(seen.values())


def _allowed_filter(raw_servers: dict[str, Any],
                    on_unknown_only: Callable[[list[str]], None] | None) -> set[str] | None:
    """Folded allowlist from LAZY_MCP_ONLY, reporting undeclared names via callback; None when unset."""
    only = only_servers()
    if only is None:
        return None
    declared = {
        fold_server_name(name)
        for name, srv in raw_servers.items()
        if isinstance(srv, dict) and name != "lazy-mcp"
    }
    unknown = [name for name in only if fold_server_name(name) not in declared]
    if unknown and on_unknown_only is not None:
        on_unknown_only(unknown)
    return {fold_server_name(name) for name in only}


def served_by_gateway(srv: dict[str, Any], cli: str, placement) -> bool:
    """Whether this gateway, mounted in `cli`, serves `srv`: the placement rule's one answer.

    It used to serve every `lazy: true` server to every CLI, so a server mounted directly in a CLI was also in
    that CLI's gateway, and `targets` and `enabled` were ignored. It now asks `mcp_placement.gateway_serves`,
    which routes behind it what the plan says is lazy. A gateway that was never told its CLI (a config written
    before this) keeps the old behaviour until the next guard cycle rewrites it.
    """
    if cli and placement is not None:
        return placement.gateway_serves(srv, cli)
    return bool(srv.get("lazy")) or srv.get("exposure") == "lazy"


def missing_credentials(srv: dict[str, Any], credentials: lazy_env.Credentials) -> list[str]:
    """The variables this entry needs and this session does not have.

    What counts: `require_env` (the manifest's own gate), a bearer token it declares (`auth.env`), and any
    `env` entry that is a plain reference to a secret-looking variable. A missing one used to make a server
    vanish from the index, or fail with a bare 401, with nothing saying why.
    """
    needed: list[str] = []
    if srv.get("require_env"):
        needed.append(str(srv["require_env"]))
    auth = srv.get("auth")
    if isinstance(auth, dict) and auth.get("env"):
        needed.append(str(auth["env"]))
    if isinstance(srv.get("env"), dict):
        for value in srv["env"].values():
            match = PURE_REFERENCE.match(str(value).strip())
            if match and lazy_env.is_secret_name(match.group(1)):
                needed.append(match.group(1))
    seen: list[str] = []
    for name in needed:
        if name not in seen and not credentials.declared(name):
            seen.append(name)
    return seen


def expand_env_value(value: str, ctx: dict[str, str], credentials: lazy_env.Credentials,
                     expand_templates: Callable[[str], str]) -> str:
    """An `env` value of a server entry. A plain `${NAME}` is the credential the entry says it needs: it is looked
    up everywhere a credential can live. Anything composed (`prefix-${NAME}`) only sees the process and the session."""
    text = expand_templates(value)
    match = PURE_REFERENCE.match(text.strip())
    if match and match.group(1) not in ctx:
        return credentials.declared(match.group(1))
    return credentials.expand(text, ctx)


def platform_entry(srv: dict[str, Any]) -> dict[str, Any]:
    """The entry as this operating system reads it: the `windows` block laid over the shared fields."""
    entry = dict(srv)
    if sys.platform == "win32" and "windows" in entry:
        win_override = entry.pop("windows")
        if isinstance(win_override, dict):
            entry.update(win_override)
    return entry


def prepare_entry(name: str, srv: dict[str, Any], ctx: dict[str, str], credentials: lazy_env.Credentials,
                  expand_templates: Callable[[str], str]) -> dict[str, Any] | None:
    """A manifest entry ready to spawn: platform override applied, placeholders and templates expanded.

    Carries `_unavailable` (why it cannot work in this session) instead of being dropped, so the index can say
    "needs VERCEL_API_TOKEN" rather than leave the server out in silence. None when the entry is unusable.
    """
    entry = platform_entry(srv)
    entry.setdefault("readonly", False)
    entry.setdefault("readonly_tools", [])
    missing = missing_credentials(entry, credentials)
    if missing:
        entry["_unavailable"] = "needs " + ", ".join(missing) + " in this session's environment"
    # DEPS_WORKSPACE is a SELF-PRESERVING token here: its real value is
    # known only at spawn time, after provisioning. Expanding it now to
    # anything else (including '') would destroy the token before the
    # spawn can substitute the provisioned workspace.
    load_ctx = dict(ctx)
    load_ctx["DEPS_WORKSPACE"] = "${DEPS_WORKSPACE}"
    try:
        if entry.get("command"):
            entry["command"] = credentials.expand(expand_templates(str(entry["command"])), load_ctx)
        if isinstance(entry.get("args"), list):
            entry["args"] = [credentials.expand(expand_templates(str(a)), load_ctx) for a in entry["args"]]
        if entry.get("url"):
            entry["url"] = credentials.expand(expand_templates(str(entry["url"])), load_ctx)
        if isinstance(entry.get("env"), dict):
            entry["env"] = {k: expand_env_value(str(v), load_ctx, credentials, expand_templates)
                            for k, v in entry["env"].items()}
    except Exception as exc:
        # Fail closed per entry: this server is withdrawn from the
        # index with the reason on stderr, instead of spawning literal
        # {{ }} text or taking the whole index down with it.
        print(f"[lazy-mcp] server '{name}' withdrawn: inline template error ({exc})", file=sys.stderr)
        return None
    return entry


def lazy_servers(data: dict[str, Any], ctx: dict[str, str], credentials: lazy_env.Credentials,
                 expand_templates: Callable[[str], str],
                 on_unknown_only: Callable[[list[str]], None] | None = None) -> dict[str, dict[str, Any]]:
    """The servers behind this gateway for the CLI it serves (placeholders expanded; `_unavailable` says why one
    cannot work)."""
    cli = served_cli()
    placement = placement_module() if cli else None
    raw_servers = data.get("servers") or {}
    allowed = _allowed_filter(raw_servers, on_unknown_only)
    out: dict[str, dict[str, Any]] = {}
    for name, srv in raw_servers.items():
        if not isinstance(srv, dict) or name == "lazy-mcp" or not served_by_gateway(srv, cli, placement):
            continue
        if allowed is not None and fold_server_name(name) not in allowed:
            continue
        entry = prepare_entry(name, srv, ctx, credentials, expand_templates)
        if entry is not None:
            out[name] = entry
    return out


def served_entry(name: str, data: dict[str, Any], ctx: dict[str, str], credentials: lazy_env.Credentials,
                 expand_templates: Callable[[str], str],
                 on_unknown_only: Callable[[list[str]], None] | None = None) -> dict[str, Any] | None:
    """One server's entry regardless of where the plan places it (the trimming shim serves a server mounted directly)."""
    raw_servers = data.get("servers") or {}
    allowed = _allowed_filter(raw_servers, on_unknown_only)
    if allowed is not None and fold_server_name(name) not in allowed:
        return None
    srv = raw_servers.get(name)
    return prepare_entry(name, srv, ctx, credentials, expand_templates) if isinstance(srv, dict) else None
