"""Rendered-config MCP checks: expected vs rendered names, fan-out copies, drift.

These compare what the manifest says a CLI should launch with what its native
config actually holds, without starting anything.
"""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

from nexgen_core.checks.mcp_rendered import CLI_RENDER_SPECS, expected_and_rendered
from nexgen_core.i18n import t
from nexgen_core.jsonc import parse_jsonc
from nexgen_core.mcp_render.dsh_profiles import served_patches
from nexgen_core.paths import (
    ANTIGRAVITY_CONSUMER_DIRS,
    antigravity_config,
    antigravity_configs,
    claude_config,
    claude_desktop_config,
    codex_config,
    openclaw_config,
)
from nexgen_core.renderer import McpRenderer
from nexgen_core.report import CheckOutcome, Severity


# ---- Rendered-config drift (expected vs rendered names) ---------------------

def _missing_servers(broken_parts: list[str], extra_parts: list[str], remedy) -> CheckOutcome:
    """A server the manifest expects is absent from a rendered config."""
    extra = "Extra servers (not in the manifest, additively preserved): " + "; ".join(extra_parts)
    return CheckOutcome(
        id="mcp.rendered_configs",
        severity=Severity.BROKEN,
        message=t(
            "Some CLIs' MCP configs are missing servers expected by the manifest: {parts}",
            parts="; ".join(broken_parts),
        ),
        action=t("Run 'nexgen sync' to regenerate them."),
        remedy=remedy,
        detail=extra if extra_parts else None,
    )


def check_mcp_configs_rendered(vault_data: Path, home: Path) -> CheckOutcome:
    """Compares, for each CLI, the set of servers expected by the manifest
    with the set actually rendered in its native config.

    A server expected but missing from the rendered config is drift the
    user didn't choose: BROKEN. A server present in the config but outside
    the manifest isn't necessarily a problem (the render additively
    preserves the user's live servers): it's only noted in the detail, it
    doesn't fail the check. A CLI that was never launched (no config file)
    is not a failure: it's undetermined, because that CLI might simply
    never have been used on this machine.
    """
    renderer = McpRenderer(vault_data=vault_data, home=home)

    def remedy() -> bool:
        renderer.render_all(write=True)
        return True

    cli_paths = _rendered_paths(renderer, home)

    broken_parts: list[str] = []
    undetermined_parts: list[str] = []
    extra_parts: list[str] = []
    waiting_for_key: list[str] = []

    _collect_rendered_drift(renderer, cli_paths, broken_parts, undetermined_parts, extra_parts, waiting_for_key)

    if broken_parts:
        return _missing_servers(broken_parts, extra_parts, remedy)
    if undetermined_parts:
        return CheckOutcome(
            id="mcp.rendered_configs",
            severity=Severity.UNDETERMINED,
            message=t(
                "Some assistants were not running, so I could not check their connectors: {parts}",
                parts="; ".join(undetermined_parts),
            ),
            action=t("Start the assistants named above, then run 'nexgen doctor' again."),
        )

    if waiting_for_key:
        # A connector whose key is not set here is not rendered here: there is nothing to verify, and
        # a fresh install would otherwise fail `--strict` for the keys nobody has typed yet.
        return CheckOutcome(
            id="mcp.rendered_configs",
            severity=Severity.SKIPPED,
            message=t("Connectors that wait for a key were not checked: {parts}", parts="; ".join(waiting_for_key)),
        )
    return CheckOutcome(
        id="mcp.rendered_configs",
        severity=Severity.OK,
        message=t("MCP configuration files generated and aligned for all active CLIs"),
    )




def _with_served(paths: dict[str, Path], home: Path) -> dict[str, Path]:
    """Adds the files of OpenClaw and DeepSeek Harness only on a machine that has them: no file, no finding elsewhere."""
    from nexgen_core.runtimes.dsh import DshRuntime
    from nexgen_core.runtimes.openclaw import OpenClawRuntime

    if OpenClawRuntime().is_installed(home):
        paths["openclaw"] = openclaw_config(home)
    if DshRuntime().is_installed(home):
        # One entry per served profile that exists: `dsh` is the desktop app's, the others are `dsh:<profile>`.
        for profile, patch in served_patches(home):
            paths["dsh" if profile == "desktop" else f"dsh:{profile}"] = patch
    return paths


def _rendered_paths(renderer: McpRenderer, home: Path) -> dict[str, Path]:
    return _with_served(_native_paths(renderer, home), home)


def _native_paths(renderer: McpRenderer, home: Path) -> dict[str, Path]:
    return {
        "claude": claude_config(home),
        # The Desktop app owns this file's preferences: a missing file only
        # means the app never launched here, same as any other CLI.
        "claude-desktop": claude_desktop_config(home),
        # Canonical first; a machine Antigravity itself configured (never
        # rendered here) may only carry a fan-out copy -- same content,
        # read-only check, so the first existing file wins.
        "antigravity": next(
            (p for p in antigravity_configs(home) if p.is_file()),
            antigravity_config(home),
        ),
        "codex": codex_config(home),
        "opencode": renderer.opencode_config_path(),
    }


def _collect_rendered_drift(
    renderer: McpRenderer, cli_paths: dict[str, Path], broken_parts: list[str],
    undetermined_parts: list[str], extra_parts: list[str], waiting_for_key: list[str],
) -> None:
    for cli, path in cli_paths.items():
        error, expected, rendered = expected_and_rendered(renderer, cli, path)
        if error and error.startswith("template:"):
            # Apply would fail exactly like this: a fault, not ignorance.
            broken_parts.append(error.removeprefix("template: "))
            continue
        if not expected:
            continue  # nothing expected for this CLI on this manifest
        if error:
            undetermined_parts.append(error)
            continue

        base = cli.partition(":")[0]
        spec = CLI_RENDER_SPECS[base]
        norm_expected = {spec.normalize(name): name for name in expected}
        missing_norm = set(norm_expected) - rendered
        missing = {norm_expected[n] for n in missing_norm}
        # Env-gated servers this process cannot resolve are manifest servers
        # all the same: never extras. Absent from disk they are unknowable
        # here, not missing, so the guard and the shell agree.
        gated = {spec.normalize(name): name for name in renderer.env_gated_server_names(base)}
        extra = rendered - set(norm_expected) - set(gated)
        unknowable = sorted(gated[n] for n in set(gated) - rendered)
        if unknowable:
            waiting_for_key.append(f"{cli}: {', '.join(unknowable)} (" + t("a key it needs is not set in this process") + ")")

        if missing:
            broken_parts.append(f"{cli}: missing {', '.join(sorted(missing))}")
        if extra:
            extra_parts.append(f"{cli}: {', '.join(sorted(extra))}")


# ---- Content-drift helpers (server tables) -----------------------------------

#: Where each CLI keeps its server table inside its parsed config.
_SERVER_TABLE_PATH: dict[str, tuple[str, ...]] = {
    "claude": ("mcpServers",),
    "claude-desktop": ("mcpServers",),
    "antigravity": ("mcpServers",),
    "codex": ("mcp_servers",),
    "opencode": ("mcp", "servers"),
    "openclaw": ("mcp", "servers"),
    "dsh": (),  # a YAML patch: `_server_table` reads its own `mcp-manager` entry
}


def _server_table(cli: str, text: str) -> dict:
    """The server table out of a config's text, in that CLI's own format."""
    if cli == "dsh":
        from nexgen_core.mcp_render.dsh import server_table

        return server_table(text)
    if cli == "codex":
        data = tomllib.loads(text)
    elif cli == "opencode":
        data = parse_jsonc(text) if text.strip() else {}
    else:
        data = json.loads(text) if text.strip() else {}
    for key in _SERVER_TABLE_PATH[cli]:
        data = data.get(key, {}) if isinstance(data, dict) else {}
    return data if isinstance(data, dict) else {}


def _changed_server_names(cli: str, old_text: str, new_text: str) -> list[str]:
    """Names whose entry differs between two texts of one config (added, changed or dropped)."""
    old, new = _server_table(cli, old_text), _server_table(cli, new_text)
    return sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))


# ---- Antigravity fanout --------------------------------------------------------

def check_antigravity_fanout(vault_data: Path, home: Path) -> CheckOutcome:
    """Every folder Antigravity reads its MCP servers from must hold the canonical file.

    The rendered-configs check reads only the canonical file, so a fan-out
    copy that drifted (Antigravity itself wrote to it, or it was edited by
    hand) stayed invisible until Antigravity launched that copy. A copy is
    fine when it is a link to the canonical file, or a real file with the
    same bytes. The remedy re-runs the Antigravity render: a diverged copy is
    backed up, and the servers only it held are carried into the canonical file.
    """
    canonical = antigravity_config(home)
    if not canonical.is_file():
        return CheckOutcome(
            id="mcp.antigravity_fanout",
            severity=Severity.UNDETERMINED,
            message=t("Antigravity's MCP configuration has not been rendered on this machine yet, so its copies were not compared."),
        )
    canonical_bytes = canonical.read_bytes()
    diverged: list[str] = []
    for directory in ANTIGRAVITY_CONSUMER_DIRS:
        path = home / ".gemini" / directory / "mcp_config.json"
        if path.is_symlink():
            try:
                same = path.resolve() == canonical.resolve()
            except OSError:
                same = False
            if not same:
                diverged.append(f"{directory} (" + t("points elsewhere") + ")")
        elif path.is_file():
            if path.read_bytes() != canonical_bytes:
                diverged.append(f"{directory} (" + t("differs") + ")")
        elif path.parent.is_dir():
            # The folder exists, so Antigravity has run here and the copy should be there too.
            diverged.append(f"{directory} (" + t("missing") + ")")
        # A folder that was never created is simply not a place this machine uses yet.

    if not diverged:
        return CheckOutcome(
            id="mcp.antigravity_fanout",
            severity=Severity.OK,
            message=t("Antigravity's MCP configuration is the same in every folder it reads from"),
        )

    renderer = McpRenderer(vault_data=vault_data, home=home)

    def remedy() -> bool:
        renderer.render_antigravity(write=True)
        return True

    return CheckOutcome(
        id="mcp.antigravity_fanout",
        severity=Severity.BROKEN,
        message=t(
            "Antigravity reads its MCP servers from folders that no longer match the canonical file: {parts}",
            parts=", ".join(diverged),
        ),
        action=t("Run 'nexgen sync' to point every folder back at the canonical file."),
        remedy=remedy,
    )


# ---- Content drift (would apply change anything) ------------------------------

def check_mcp_content_drift(vault_data: Path, home: Path, engine_root: Path | None = None) -> CheckOutcome:
    """Would `apply` change what a CLI actually launches?

    The names check above passes when a server is listed, whatever its
    command, arguments, environment or timeouts say. A manifest edit that
    changes a server (a new pin, a longer timeout) therefore showed as
    healthy until the next guard cycle happened to rewrite the file. This
    asks the renderer itself, in preview, and reports exactly the servers
    whose rendered entry would change. A CLI that was never launched has no
    file to compare and is left to the names check. The engine root is part
    of what gets rendered (the HTTP bridge's path), so the caller passes the
    one it is running from.
    """
    renderer = McpRenderer(vault_data=vault_data, engine_root=engine_root, home=home)
    paths = _with_served({
        "claude": claude_config(home),
        "claude-desktop": claude_desktop_config(home),
        "antigravity": antigravity_config(home),
        "codex": codex_config(home),
        "opencode": renderer.opencode_config_path(),
    }, home)
    drifted: list[str] = []
    skipped: list[str] = []
    _collect_content_drift(renderer, paths, drifted, skipped)

    def remedy() -> bool:
        renderer.render_all(write=True)
        return True

    if drifted:
        return CheckOutcome(
            id="mcp.rendered_content",
            severity=Severity.WARN,
            message=t(
                "Some CLI configurations no longer match what the manifest would write: {parts}",
                parts="; ".join(drifted),
            ),
            action=t("Run 'nexgen sync' to regenerate them (the guard cycle does it on its own too)."),
            remedy=remedy,
        )
    if skipped:
        return CheckOutcome(
            id="mcp.rendered_content",
            severity=Severity.UNDETERMINED,
            message=t("Could not compare these CLI configurations with the manifest: {parts}", parts="; ".join(skipped)),
        )
    return CheckOutcome(
        id="mcp.rendered_content",
        severity=Severity.OK,
        message=t("Every CLI configuration matches what the manifest would write"),
    )


def _collect_content_drift(
    renderer: McpRenderer, paths: dict[str, Path], drifted: list[str], skipped: list[str],
) -> None:
    for cli, path in paths.items():
        if not path.is_file():
            continue
        try:
            base = cli.partition(":")[0]
            text = renderer.pending_changes(base).get(path)
            if text is None:
                continue
            names = _changed_server_names(base, path.read_text(encoding="utf-8"), text)
        except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
            skipped.append(f"{cli} ({exc})")
            continue
        drifted.append(f"{cli}: {', '.join(names)}" if names else f"{cli}: " + t("settings outside the server list"))

