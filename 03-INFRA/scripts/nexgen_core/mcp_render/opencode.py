"""OpenCode 2 MCP dialect (native `mcp.servers`, V1 migration included)."""
from __future__ import annotations

import json
import re
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.jsonc import parse_jsonc, remove_jsonc_top_level_value, set_jsonc_top_level_value
from nexgen_core.mcp_render import local_providers, merge_entry
from nexgen_core import local_chat
from nexgen_core.opencode_compat import supports_v2

#: The per-server keys this renderer writes. Anything else in an existing entry is the
#: user's, or OpenCode's own state (`enabled`, `disabled`), and survives a render.
_OWNED_KEYS = frozenset({"type", "command", "environment", "url", "headers", "oauth", "timeout"})


def _opencode_timeouts(timeouts: Any) -> dict[str, int]:
    """Map canonical seconds to OpenCode 2's millisecond timeout names."""
    if not isinstance(timeouts, dict):
        return {}
    mapped = {}
    for source, target in (("startup", "startup"), ("tool", "execution")):
        try:
            millis = int(float(timeouts[source]) * 1000)
            if millis > 0:
                mapped[target] = millis
        except (KeyError, ValueError, TypeError, OverflowError):
            pass
    return mapped

def _load_existing_config(cfg_file: Any) -> tuple[dict[str, Any], str]:
    """Reads the live OpenCode config, comment-tolerant like OpenCode itself."""
    existing: dict[str, Any] = {}
    raw_existing = ""
    if cfg_file.is_file():
        # `utf-8-sig`: the BOM an editor can leave at the top is not part of the file
        # OpenCode reads, and it made the render refuse a config that was valid.
        raw_existing = cfg_file.read_text(encoding="utf-8-sig")
        try:
            # OpenCode reads `opencode.json` with the same comment-tolerant parser as
            # `opencode.jsonc`; a strict parse here turned a commented file that
            # OpenCode itself loads fine into "invalid JSON" and a render that never ran.
            existing = parse_jsonc(raw_existing) if raw_existing.strip() else {}
        except Exception as exc:  # noqa: BLE001 - render fallback, never raises
            raise ValueError(f"Could not parse {cfg_file}: invalid JSON/JSONC ({exc})")
        if not isinstance(existing, dict):
            raise ValueError(f"Could not parse {cfg_file}: expected a JSON object")
    return existing, raw_existing


def _migrated_mcp_state(existing: dict[str, Any], cfg_file: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Splits the stored `mcp` block into config plus migrated V1 servers."""
    raw_mcp = existing.get("mcp", {})
    if not isinstance(raw_mcp, dict):
        raise ValueError(f"Could not render {cfg_file}: mcp must be an object")
    if "servers" in raw_mcp:
        if not isinstance(raw_mcp["servers"], dict):
            raise ValueError(f"Could not render {cfg_file}: mcp.servers must be an object")
        mcp_config = dict(raw_mcp)
        mcp_servers = dict(raw_mcp["servers"])
    else:
        # The old flat layout is no longer the written contract. Move
        # unknown live servers as well, normalizing fields V2 rejects.
        mcp_config = {}
        mcp_servers = {}
        for name, entry in raw_mcp.items():
            if not isinstance(entry, dict):
                raise ValueError(f"Could not migrate {cfg_file}: MCP server {name!r} must be an object")
            migrated = dict(entry)
            enabled = migrated.pop("enabled", None)
            if enabled is False:
                migrated["disabled"] = True
            if isinstance(migrated.get("timeout"), int):
                migrated["timeout"] = {"execution": migrated["timeout"]}
            oauth = migrated.get("oauth")
            if isinstance(oauth, dict):
                oauth_fields = {
                    "clientId": "client_id",
                    "clientSecret": "client_secret",
                    "callbackPort": "callback_port",
                    "redirectUri": "redirect_uri",
                    "authServerMetadataUrl": "auth_server_metadata_url",
                }
                migrated["oauth"] = {oauth_fields.get(k, k): v for k, v in oauth.items()}
            mcp_servers[name] = migrated
    return mcp_config, mcp_servers


def _build_entry(srv: dict[str, Any]) -> dict[str, Any]:
    """One manifest server as its native OpenCode entry."""
    mapped = _opencode_timeouts(srv.get("timeouts"))
    if srv.get("transport") == "http" or srv.get("url"):
        url_env = srv.get("url_env")
        url = f"{{env:{url_env}}}" if url_env else srv["url"]
        auth_env = srv.get("auth", {}).get("env") if isinstance(srv.get("auth"), dict) else ""
        headers = {"Authorization": f"Bearer {{env:{auth_env}}}"} if auth_env else {}
        entry: dict[str, Any] = {
            "type": "remote",
            "url": url,
        }
        if auth_env:
            entry["headers"] = headers
            entry["oauth"] = False
        elif srv.get("oauth"):
            # OpenCode handles the OAuth flow itself (discovery,
            # dynamic registration, tokens outside the config):
            # no headers, no client secrets in the config. An
            # explicit `oauth_client_id` (a public identifier, never
            # a secret) is forwarded for providers that do not
            # support dynamic client registration, e.g. Google
            # Workspace MCP.
            oauth_config: dict[str, Any] = {}
            client_id = srv.get("oauth_client_id")
            if isinstance(client_id, str) and client_id.strip():
                oauth_config["client_id"] = client_id.strip()
            if oauth_config:
                entry["oauth"] = oauth_config
        elif srv.get("oauth") is False and "oauth" in srv:
            entry["oauth"] = False
    else:
        cmd_list = [srv.get("command", "")] + list(srv.get("args", []))
        entry = {
            "type": "local",
            "command": cmd_list,
        }
        if srv.get("env"):
            entry["environment"] = srv["env"]
    if mapped:
        entry["timeout"] = mapped
    return entry


def _apply_servers(
    servers: dict[str, Any],
    mcp_servers: dict[str, Any],
    tools_cfg: dict[str, Any],
    permissions: list[Any],
) -> None:
    """Mounts every resolved server and records its tool-deny rules."""
    for name, srv in servers.items():
        mcp_servers[name] = merge_entry(mcp_servers.get(name), _build_entry(srv), _OWNED_KEYS)
        # V2 denies tools through permissions, including Code Mode tools.
        deny = srv.get("tools_deny")
        if isinstance(deny, list) and deny:
            for tool in deny:
                action = re.sub(r"[^A-Za-z0-9_-]", "_", f"{name}_{tool}")
                rule = {"action": action, "resource": "*", "effect": "deny"}
                if rule not in permissions:
                    permissions.append(rule)
                if tools_cfg.get(action) is False:
                    tools_cfg.pop(action)


def _prune_unmounted(renderer: Any, mcp_servers: dict[str, Any], servers: dict[str, Any]) -> None:
    """Drops retired and env-unmounted servers from the preserved set."""
    for retired in renderer.retired_server_names():
        mcp_servers.pop(retired, None)
    renderer._drop_unmounted(mcp_servers, servers, cli_target="opencode")


def _finalize_state(
    existing: dict[str, Any],
    mcp_config: dict[str, Any],
    mcp_servers: dict[str, Any],
    tools_cfg: dict[str, Any],
    permissions: list[Any],
) -> bool:
    """Merges tools/permissions/mcp into the existing config. Returns the websearch-drop flag."""
    # This renderer owns MCP entries, not the user's native tool choices.
    # In particular, websearch remains available as a fallback when the
    # Firecrawl connector is unavailable. One exception, once: the
    # previous renderer forced `tools.websearch = false` together with
    # `websearch = "parallel"` on every machine it touched, so a bare
    # `false` paired with that exact marker is the old engine's
    # fingerprint, not a human choice. It is dropped so the documented
    # fallback lane works again; any other value (true, an object, a
    # named provider) is the user's and stays exactly as it is.
    if tools_cfg.get("websearch") is False and existing.get("websearch") == "parallel":
        tools_cfg.pop("websearch")
        existing.pop("websearch", None)
        drop_engine_websearch = True
    else:
        drop_engine_websearch = False
    if "tools" in existing or tools_cfg:
        existing["tools"] = tools_cfg
    if permissions:
        existing["permissions"] = permissions
    mcp_config["servers"] = mcp_servers
    existing["mcp"] = mcp_config
    return drop_engine_websearch


def _persist_config(
    renderer: Any,
    cfg_file: Any,
    raw_existing: str,
    existing: dict[str, Any],
    mcp_config: dict[str, Any],
    tools_cfg: dict[str, Any],
    old_tools_cfg: dict[str, Any],
    permissions: list[Any],
    old_permissions: list[Any],
    drop_engine_websearch: bool,
    write: bool,
    drop_v2_permissions: bool = False,
    providers: tuple[str, dict] | None = None,
) -> None:
    """JSONC-aware write of the merged config, preserving file comments."""
    if write:
        # JSONC-aware for either file name: preserves the existing file's
        # comments instead of overwriting them with plain JSON.
        if raw_existing.strip():
            content = set_jsonc_top_level_value(raw_existing, "mcp", mcp_config)
            if "tools" in existing and tools_cfg != old_tools_cfg:
                content = set_jsonc_top_level_value(content, "tools", tools_cfg)
            if permissions and permissions != old_permissions:
                content = set_jsonc_top_level_value(content, "permissions", permissions)
            if drop_v2_permissions:
                content = remove_jsonc_top_level_value(content, "permissions")
            if drop_engine_websearch:
                content = remove_jsonc_top_level_value(content, "websearch")
            if providers:
                content = set_jsonc_top_level_value(content, *providers)
        else:
            # File missing or empty: no comments to preserve.
            content = json.dumps(existing, indent=2) + "\n"
        renderer._backup_and_write(cfg_file, content)


def render(renderer, write: bool = False) -> tuple[bool, str]:
    """Generates native OpenCode 2 MCP config and migrates flat V1 entries."""
    servers = renderer.load_resolved_servers("opencode")
    cfg_file = renderer.opencode_config_path()
    existing, raw_existing = _load_existing_config(cfg_file)
    mcp_config, mcp_servers = _migrated_mcp_state(existing, cfg_file)
    _prune_unmounted(renderer, mcp_servers, servers)
    tools_cfg: dict[str, Any] = dict(existing.get("tools") or {})
    old_tools_cfg = dict(tools_cfg)
    permissions = existing.get("permissions", [])
    if not isinstance(permissions, list):
        raise ValueError(f"Could not render {cfg_file}: permissions must be an array")
    permissions = list(permissions)
    old_permissions = list(permissions)
    _apply_servers(servers, mcp_servers, tools_cfg, permissions)
    drop_v2_permissions = False
    if not supports_v2():
        # A V1 CLI rejects the entire config when the V2 `permissions` array is
        # present ("V2 permissions are not supported by OpenCode V1"), so the CLI
        # never starts and the provider it backs disappears. Absent the key, the
        # file loads and the guardrail still comes from the plugin and sidecar.
        # The tool denies added just above are V2 only: on a V1 machine the
        # trimming shim (mcp-trim.py) still enforces them.
        if "permissions" in existing:
            existing.pop("permissions", None)
            drop_v2_permissions = True
        permissions = []
        old_permissions = []
    drop_engine_websearch = _finalize_state(existing, mcp_config, mcp_servers, tools_cfg, permissions)
    providers = local_providers.opencode_change(existing, local_providers.declared(renderer.home), supports_v2())
    if providers:
        existing[providers[0]] = providers[1]
    _persist_config(
        renderer,
        cfg_file,
        raw_existing,
        existing,
        mcp_config,
        tools_cfg,
        old_tools_cfg,
        permissions,
        old_permissions,
        drop_engine_websearch,
        write,
        drop_v2_permissions=drop_v2_permissions,
        providers=providers,
    )
    local_chat.write_locks(renderer, supports_v2(), write)
    return True, t("OpenCode configuration updated")
