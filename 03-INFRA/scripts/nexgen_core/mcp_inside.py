"""`nexgen mcp plan --inside`: what is behind the gateway, what each server is for and whether it is used here.

One job: join the manifest, the gateway's own records of this machine (`lazy_records`) and the variables a
server lacks into one row per server, short enough to read on a phone. Read-only: it starts no server, removes
nothing, and prints variable names, never values or addresses.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

from nexgen_core import lazy_records, mcp_trials, secret_shapes
from nexgen_core.cli import machine_out
from nexgen_core.config import ConfigError, load_mcp_manifest
from nexgen_core.i18n import t
from nexgen_core.mcp_placement import CLIS, DIRECT, GATEWAY, gateway_serves, place
from nexgen_core.mcp_state import apply_state_overrides
from nexgen_core.modules import load_catalog
from nexgen_core.paths import resolve_home
from nexgen_core.spaces import node as spaces_node

ENGINE = Path(__file__).resolve().parents[2]
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")
_ADDRESS = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://\S+")
_PURPOSE_CHARS = 120


def _gateway_modules():
    """The gateway's own manifest and environment modules: the one rule for what a server lacks."""
    folder = str(ENGINE / "agent-universal-layer" / "mcp")
    if folder not in sys.path:
        sys.path.append(folder)
    import lazy_env
    import lazy_manifest

    return lazy_env, lazy_manifest


def _missing_env(srv: dict[str, Any]) -> list[str]:
    """The names of the variables this entry needs and this session does not have, as the gateway counts them."""
    lazy_env, lazy_manifest = _gateway_modules()
    config_home = os.environ.get("XDG_CONFIG_HOME") or str(resolve_home() / ".config")
    credentials = lazy_env.Credentials(lambda: lazy_env.machine_environment(config_home, ((), {}))[1])
    names = lazy_manifest.missing_credentials(lazy_manifest.platform_entry(srv), credentials)
    return [name for name in names if _ENV_NAME.match(name)]


def _module_labels() -> dict[str, str]:
    """server -> the label of the engine module that mounts it."""
    return {server: module.label for module in load_catalog(ENGINE).values() for server in module.mcp_servers}


def _purpose(name: str, srv: dict[str, Any], labels: dict[str, str]) -> str | None:
    """One line saying what the server is for: the entry's `description`, else the module catalog."""
    text = srv.get("description") or labels.get(name)
    if not isinstance(text, str) or not text.strip():
        return None
    line = _ADDRESS.sub("[url]", text.strip().splitlines()[0])
    return secret_shapes.redact(line)[:_PURPOSE_CHARS]


def _printable(tools) -> list[str]:
    """Tool names safe to repeat: they come from other programs and from what a model typed."""
    return sorted(tool for tool in set(tools) if _TOOL_NAME.match(tool) and secret_shapes.redact(tool) == tool)


def _row(name: str, srv: dict[str, Any], seen: dict[str, Any] | None, since: str | None,
         listed: list[str] | None, labels: dict[str, str]) -> dict[str, Any]:
    """One server behind the gateway. Without a log its use is unknown (None), which is not "never"."""
    seen = seen or {"calls": 0, "loads": 0, "last_used": None, "tools": set()}
    tools = _printable(listed if listed is not None else seen["tools"])
    source = "listed" if listed is not None else ("used" if tools else None)
    return {
        "server": name,
        "purpose": _purpose(name, srv, labels),
        "calls": seen["calls"] if since else None,
        "loads": seen["loads"] if since else None,
        "last_used": seen["last_used"],
        "never_used": seen["calls"] == 0 if since else None,
        "missing_env": _missing_env(srv),
        "tools": tools,
        "tools_source": source,
        "gateway_clis": [cli for cli in CLIS if gateway_serves(srv, cli, name)],
        "direct_clis": [cli for cli in CLIS if place(srv, cli).kind == DIRECT],
        "trial": "_trial_expires" in srv,
    }


def build(manifest_path) -> dict[str, Any]:
    """The view as data: since when this machine has a log, and one row per server, most used first."""
    declared = spaces_node.effective(load_mcp_manifest(manifest_path).get("servers", {}), manifest_path)
    servers = apply_state_overrides(mcp_trials.overlay(declared))
    log = lazy_records.audit_log_path()
    since, usage = lazy_records.read_usage(log)
    listed = lazy_records.read_tools(lazy_records.tools_path(log))
    labels = _module_labels()
    rows = [
        _row(name, srv, usage.get(name), since, listed.get(name), labels)
        for name, srv in servers.items()
        if name != GATEWAY and isinstance(srv, dict) and any(gateway_serves(srv, cli, name) for cli in CLIS)
    ]
    rows.sort(key=lambda row: (-(row["calls"] or 0), row["server"]))
    return {"scope": "this machine only", "since": since, "servers": rows}


def _use_text(row: dict[str, Any], since: str | None) -> str:
    if row["calls"] is None:
        return t("use unknown")
    if row["calls"]:
        return t("{count} call(s), last {date}", count=row["calls"], date=row["last_used"])
    text = t("never used on this machine since {since}", since=since)
    return text + (", " + t("loaded {count} time(s)", count=row["loads"]) if row["loads"] else "")


def _line(row: dict[str, Any], since: str | None) -> str:
    parts = [_use_text(row, since)]
    if row["missing_env"]:
        parts.append(t("missing {names}", names=", ".join(row["missing_env"])))
    if row["tools_source"] == "listed":
        parts.append(t("{count} tool(s)", count=len(row["tools"])))
    if row["direct_clis"]:
        parts.append(t("direct in {clis}, not counted there", clis=", ".join(row["direct_clis"])))
    if row["trial"]:
        parts.append(t("on trial"))
    if row["purpose"]:
        parts.append(row["purpose"][:60])
    return f"{row['server']}: " + "; ".join(parts)


def render(view: dict[str, Any]) -> str:
    """A heading, one line per server, and how to act. No table: it is read on a phone."""
    count, since = len(view["servers"]), view["since"]
    if since:
        head = t("Behind lazy-mcp: {count} server(s). Counted on this machine only, log since {since}.",
                 count=count, since=since)
    else:
        head = t("Behind lazy-mcp: {count} server(s). No usage log on this machine yet, so use is unknown.", count=count)
    lines = [head, ""] + [_line(row, since) for row in view["servers"]]
    lines += ["", t("Nothing is removed from here. Mount one directly: nexgen mcp exposure <name> eager. "
                    "Take one away: nexgen mcp remove <name>.")]
    return "\n".join(lines)


def _manifest_path() -> Path:
    from nexgen_core.renderer import McpRenderer

    return McpRenderer().manifest_path


def main(*, as_json: bool = False) -> int:
    path = _manifest_path()
    remedy = t("Run 'nexgen doctor' to see what is wrong with the MCP manifest, then run 'nexgen mcp plan' again.")
    if not path.is_file():
        error = t("No MCP manifest at {path}", path=path)
    else:
        try:
            view = build(path)
        except (ConfigError, OSError) as exc:
            error = str(exc)
        else:
            if as_json:
                machine_out.emit({"ok": True, "changed": False, **view})
            else:
                print(render(view))
            return 0
    if as_json:
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error, file=sys.stderr)
        print(remedy, file=sys.stderr)
    return 1
