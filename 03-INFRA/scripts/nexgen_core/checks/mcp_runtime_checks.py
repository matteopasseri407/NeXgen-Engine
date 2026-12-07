"""Runtime-facing MCP checks: trials, gateway placement, commands, deps, Desktop.

These reason about what a CLI would actually be able to start on this machine,
from the rendered entries and from the machine's own state; none of them
launches a server.
"""
from __future__ import annotations

import logging
from pathlib import Path

from nexgen_core.checks.mcp_rendered import rendered_names_claude_style
from nexgen_core.checks.mcp_shared import _collect_dep_problems, _command_resolves
from nexgen_core.config import load_mcp_manifest
from nexgen_core.i18n import t
from nexgen_core.paths import claude_desktop_config
from nexgen_core.renderer import McpRenderer
from nexgen_core.report import CheckOutcome, Severity

logger = logging.getLogger("nexgen.checks.mcp")


# ---- Trials -------------------------------------------------------------------

def check_mcp_trials() -> CheckOutcome:
    """Servers on trial here: fine for a day, a leftover if they are still around."""
    from nexgen_core import mcp_trials

    running = mcp_trials.active()
    if not running:
        return CheckOutcome(id="mcp.trials", severity=Severity.OK, message=t("No MCP servers on trial"))
    names = ", ".join(f"{name} ({mcp_trials.time_left(info)} left)" for name, info in sorted(running.items()))
    return CheckOutcome(
        id="mcp.trials",
        severity=Severity.WARN,
        message=t("MCP servers on trial on this machine, not synced: {names}", names=names),
        action=t("Keep one with 'nexgen mcp promote <name>' or end it with 'nexgen mcp drop <name>'; they end by themselves anyway."),
    )


# ---- Placement (static gateway check) -----------------------------------------

def check_mcp_placement(vault_data: Path) -> CheckOutcome | None:
    """Is every CLI's gateway mounted where servers are routed behind it, and every `exposure` one we know?

    The static half of "the gateway works": it reads only the manifest. `nexgen mcp check` is the live half
    (it starts the gateway and its backends). Returns None where there is no manifest.
    """
    from nexgen_core import mcp_placement

    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    if not manifest.is_file():
        return None
    try:
        servers = load_mcp_manifest(manifest).get("servers", {})
    except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
        return CheckOutcome(id="mcp.placement", severity=Severity.UNDETERMINED,
                            message=t("The MCP manifest could not be read, so placement was not checked: {error}", error=exc))
    found = mcp_placement.problems(servers)
    if found:
        return CheckOutcome(
            id="mcp.placement",
            severity=Severity.BROKEN,
            message=t("The MCP placement is incoherent: {problems}", problems="; ".join(found)),
            action=t("Run 'nexgen mcp plan' to see it per CLI, then fix the manifest."),
        )
    return CheckOutcome(id="mcp.placement", severity=Severity.OK,
                        message=t("Every CLI's gateway is mounted where servers are routed behind it"))


# ---- Commands (executable programs) -------------------------------------------

def check_mcp_commands(vault_data: Path, home: Path) -> CheckOutcome:
    """Does every server a CLI is told to start have a program to start?

    A server whose command is not installed does not fail loudly: the CLI
    shows the connector as unavailable and the agent carries on without it.
    The names and content checks both pass on such a config.
    """
    renderer = McpRenderer(vault_data=vault_data, home=home)
    missing: dict[str, set[str]] = {}
    for cli in ("claude", "claude-desktop", "codex", "antigravity", "opencode", "openclaw", "dsh"):
        try:
            servers = renderer.load_resolved_servers(cli)
        except Exception:  # noqa: BLE001  # nexgen: allow reason="the names check already reports an unresolvable manifest"
            continue
        for name, srv in servers.items():
            if srv.get("transport") == "http" or srv.get("url"):
                continue
            command = str(srv.get("command") or "")
            if not _command_resolves(command, home):
                missing.setdefault(name, set()).add(command or "?")
    if missing:
        parts = "; ".join(f"{name} ({', '.join(sorted(cmds))})" for name, cmds in sorted(missing.items()))
        return CheckOutcome(
            id="mcp.commands",
            severity=Severity.WARN,
            message=t("Some MCP servers point at a program that is not installed here: {parts}", parts=parts),
            action=t("Install the missing program, or disable the server in the manifest on this machine."),
        )
    return CheckOutcome(
        id="mcp.commands",
        severity=Severity.OK,
        message=t("Every stdio MCP server has a program to start"),
    )


# ---- Dependencies (declared deps) ------------------------------------------------

def check_mcp_deps(manifest_path: Path, state_dir: Path) -> CheckOutcome:
    """Offline-safe check that every server declaring `deps:` is satisfiable.

    Verification only, never installs: npx pins need node on the machine;
    git pins need their pinned workspace already provisioned (the first lazy
    load provisions it). A missing workspace is a WARN, not a failure: lazy
    provisioning is the designed path, and offline is not an incident.
    """
    try:
        data = load_mcp_manifest(manifest_path)
    except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
        logger.debug("ignoring unreadable MCP manifest (%s)", type(exc).__name__)
        return CheckOutcome(
            id="mcp.deps",
            severity=Severity.UNDETERMINED,
            message=t("The MCP manifest could not be read, so declared dependencies were not checked."),
        )

    problems = _collect_dep_problems(data.get("servers"), state_dir)

    if not problems:
        return CheckOutcome(
            id="mcp.deps",
            severity=Severity.OK,
            message=t("All declared MCP dependencies are satisfied on this machine"),
        )
    return CheckOutcome(
        id="mcp.deps",
        severity=Severity.WARN,
        message=t("Some declared MCP dependencies are not provisioned yet: {problems}", problems="; ".join(problems)),
        detail=t("Git-kind dependencies are provisioned lazily at the first server load; run 'nexgen sync' once (or use the server) to provision them."),
    )


# ---- Desktop allowlist ----------------------------------------------------------

def check_desktop_allowlist(vault_data: Path, home: Path) -> CheckOutcome:
    """Manifest-known servers live in the Desktop app without being allowed.

    The Desktop renderer is default-deny (`desktop_allow: true` opts in) and
    opens for an entry that also declares `readonly: true`, because the app has
    no guardrail hooks, or for an entry that says `desktop_allow: write` (the
    owner explicitly accepts a writer there). Two findings, in order of what
    they cost: an entry flagged `true` for Desktop without `readonly` is BROKEN
    even before the app ever launches here, since the next render would be the
    one to mount a writer; a manifest-known server found live without an
    accepted flag is WARN-only and never removed, because someone put it there
    and the check's only job is to make that visible instead of letting it
    drift silently. An OK outcome names the writers on Desktop in its detail.
    """
    from nexgen_core.mcp_render.claude_desktop import (
        DESKTOP_ALLOW_KEY,
        DESKTOP_ALLOW_WRITE,
        DESKTOP_READONLY_KEY,
    )

    path = claude_desktop_config(home)
    try:
        manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
        raw = load_mcp_manifest(manifest_path).get("servers", {}) or {}
    except Exception:  # noqa: BLE001 - the manifest check already reports an unreadable manifest
        if not path.is_file():
            return CheckOutcome(
                id="mcp.desktop_allowlist",
                severity=Severity.OK,
                message=t("Claude Desktop never launched here: no allowlist to check"),
            )
        return CheckOutcome(
            id="mcp.desktop_allowlist",
            severity=Severity.UNDETERMINED,
            message=t("The MCP manifest could not be read, so the Desktop allowlist was not checked."),
        )

    def _flagged_without_readonly(name: str) -> bool:
        entry = raw.get(name)
        if not isinstance(entry, dict) or entry.get("enabled") is False:
            return False
        return entry.get(DESKTOP_ALLOW_KEY) is True and entry.get(DESKTOP_READONLY_KEY) is not True

    misflagged = sorted(name for name in raw if _flagged_without_readonly(name))
    if misflagged:
        return CheckOutcome(
            id="mcp.desktop_allowlist",
            severity=Severity.BROKEN,
            message=t(
                "Claude Desktop is allowed a server that is not declared read-only (the app has no guardrail hooks): {names}. "
                "Use 'readonly: true' if it cannot write, or 'desktop_allow: write' if it must.",
                names=", ".join(misflagged),
            ),
            action=t("Set 'readonly: true' on those entries only if they really cannot write, otherwise set 'desktop_allow: write'."),
        )

    return _check_live_desktop_allowlist(path, raw, DESKTOP_ALLOW_KEY, DESKTOP_ALLOW_WRITE)


def _check_live_desktop_allowlist(path, raw, DESKTOP_ALLOW_KEY, DESKTOP_ALLOW_WRITE):
    if not path.is_file():
        return CheckOutcome(
            id="mcp.desktop_allowlist",
            severity=Severity.OK,
            message=t("Claude Desktop never launched here: no allowlist to check"),
        )
    try:
        live = rendered_names_claude_style(path)
    except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
        return CheckOutcome(
            id="mcp.desktop_allowlist",
            severity=Severity.UNDETERMINED,
            message=t("Could not read the Claude Desktop config: {error}", error=exc),
        )

    def _unflagged(name: str) -> bool:
        entry = raw.get(name)
        if not isinstance(entry, dict) or entry.get("enabled") is False:
            return False
        allow = entry.get(DESKTOP_ALLOW_KEY)
        return allow is not True and allow != DESKTOP_ALLOW_WRITE

    denied = sorted(name for name in live if _unflagged(name))
    if denied:
        return CheckOutcome(
            id="mcp.desktop_allowlist",
            severity=Severity.WARN,
            message=t(
                "Claude Desktop runs manifest servers without the Desktop allow flag (no guardrail hooks there): {names}",
                names=", ".join(denied),
            ),
            action=t(
                "Set 'desktop_allow: true' with 'readonly: true' for a read-only server, "
                "'desktop_allow: write' for one that writes, or remove them from the Desktop config with the app closed."
            ),
        )
    writers = sorted(
        name for name in live
        if isinstance(raw.get(name), dict) and raw[name].get("enabled") is not False
        and raw[name].get(DESKTOP_ALLOW_KEY) == DESKTOP_ALLOW_WRITE
    )
    return CheckOutcome(
        id="mcp.desktop_allowlist",
        severity=Severity.OK,
        message=t("Every manifest server in Claude Desktop carries the Desktop allow flag"),
        detail=t("Write access in Claude Desktop: {names}", names=", ".join(writers)) if writers else None,
    )
