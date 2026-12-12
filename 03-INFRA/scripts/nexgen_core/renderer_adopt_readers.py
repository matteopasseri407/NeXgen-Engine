"""Read CLI MCP files into the adoption plan without changing their sources."""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Callable

import yaml

from nexgen_core import jsonc
from nexgen_core.jsonc import parse_jsonc
from nexgen_core.mcp_render import dsh_profiles
from nexgen_core.paths import dsh_profile_patch, dsh_home

_DSH_FIELDS = ("transport", "command", "args", "url", "headers", "env")
_ENV_EXPRESSION = re.compile(r'process\.env\.([A-Za-z_][A-Za-z0-9_]*)\s*\?\?\s*["\']{2}')


def _read_dsh(home: Path) -> dict:
    """Collect DSH MCP servers from its global patch and materialized profiles."""
    paths = [dsh_home(home) / "cordis.patch.yml"]
    paths.extend(dsh_profile_patch(home, profile) for profile in dsh_profiles.PROFILE_MODES)
    found: dict = {}
    for path in dict.fromkeys(paths):
        if not path.is_file():
            continue
        entries = dsh_profiles.load_yaml(path.read_text(encoding="utf-8-sig"))
        if entries is None:
            continue
        if not isinstance(entries, list):
            raise ValueError("DSH patch must be a YAML list")
        for item in entries:
            if not isinstance(item, dict):
                continue
            config = item.get("config")
            if item.get("id") == "mcp-manager" and isinstance(config, dict):
                servers = config.get("servers")
                if isinstance(servers, dict):
                    normalized = {}
                    for name, spec in servers.items():
                        normalized[name] = _dsh_spec(spec)
                    _merge_servers(found, normalized)
            rows = item.get("insert")
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict) or row.get("name") != dsh_profiles.CLIENT:
                    continue
                row_config = row.get("config")
                name = row_config.get("serverName") if isinstance(row_config, dict) else None
                if not isinstance(name, str) or not isinstance(row_config, dict):
                    continue
                spec = _dsh_spec(row_config)
                _merge_servers(found, {name: spec})
    return found


def _has_expression(value) -> bool:
    """Reject DSH values that are executable expressions instead of data."""
    if isinstance(value, dsh_profiles.JsExpr):
        return True
    if isinstance(value, dict):
        return any(_has_expression(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_expression(item) for item in value)
    return False


def _normalize_dsh_credentials(spec: dict) -> None:
    """Convert DSH credential templates to NeXgen's `${NAME}` references."""
    credential = re.compile(r"\$\{credential:([A-Za-z_][A-Za-z0-9_]*)\}")
    for field in ("env", "headers"):
        values = spec.get(field)
        if isinstance(values, dict):
            normalized = {}
            for key, value in values.items():
                if isinstance(value, dsh_profiles.JsExpr):
                    match = _ENV_EXPRESSION.fullmatch(value)
                    if not match:
                        raise ValueError("DSH MCP entry uses an unsupported dynamic credential")
                    value = "${" + match.group(1) + "}"
                normalized[key] = credential.sub(r"${\1}", value) if isinstance(value, str) else value
            spec[field] = normalized


def _dsh_spec(spec) -> dict:
    """Keep the launch fields the manifest can represent, without evaluating DSH expressions."""
    if not isinstance(spec, dict):
        return {}
    selected = {key: value for key, value in spec.items() if key in _DSH_FIELDS}
    if any(_has_expression(selected.get(key)) for key in ("transport", "command", "args", "url")):
        raise ValueError("DSH MCP entry uses a dynamic launch expression")
    _normalize_dsh_credentials(selected)
    if selected.get("transport") == "streamable-http":
        selected["transport"] = "http"
    return selected


def _merge_servers(found: dict, servers: dict) -> None:
    """Merge equivalent profile entries and reject conflicting declarations."""
    for name, spec in servers.items():
        if name in found and found[name] != spec:
            raise ValueError("DSH profiles contain conflicting MCP entries")
        found[name] = spec


def _parse_openclaw(text: str) -> dict:
    """Read OpenClaw JSON5 with the existing JSONC parser and safe YAML fallback."""
    try:
        data = parse_jsonc(text)
    except json.JSONDecodeError:
        data = yaml.safe_load(jsonc._jsonc_without_comments(text, single_quotes=True))
    if not isinstance(data, dict):
        raise ValueError("OpenClaw config must be an object")
    return data


def load_live(cli: str, home: Path, config_path: Callable[[str], Path]) -> dict | None:
    """Read one CLI's server map and return None when its configuration is absent."""
    if cli == "dsh":
        path = dsh_home(home) / "cordis.patch.yml"
        profile_paths = [dsh_profile_patch(home, profile) for profile in dsh_profiles.PROFILE_MODES]
        if not path.is_file() and not any(candidate.is_file() for candidate in profile_paths):
            return None
        return _read_dsh(home)

    path = config_path(cli)
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8-sig")
    if cli in ("claude", "claude-desktop"):
        return json.loads(text).get("mcpServers", {})
    if cli == "codex":
        data = tomllib.loads(text)
        return {
            key: {name: value for name, value in spec.items() if name != "tools"}
            for key, spec in data.get("mcp_servers", {}).items()
        }
    if cli == "antigravity":
        data = parse_jsonc(text)
        return {
            key: {name: value for name, value in spec.items() if name != "$typeName"}
            for key, spec in data.get("mcpServers", {}).items()
        }
    if cli == "opencode":
        data = parse_jsonc(text) if path.suffix in (".jsonc", ".json") else json.loads(text)
        mcp = data.get("mcp", {})
        return mcp.get("servers", mcp)
    if cli == "openclaw":
        data = _parse_openclaw(text)
        mcp = data.get("mcp", {})
        return mcp.get("servers", {}) if isinstance(mcp, dict) else {}
    return {}
