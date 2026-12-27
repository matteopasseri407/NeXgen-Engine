"""Manifest-level MCP checks: validity, orphans and unresolved secret references.

These answer questions the manifest alone can decide, or the manifest against
the files a CLI already has on disk: they never launch a server.
"""
from __future__ import annotations

import re
from pathlib import Path

from nexgen_core.checks.mcp_rendered import CLI_RENDER_SPECS, expected_and_rendered
from nexgen_core.checks.mcp_shared import _allowlist_from_raw
from nexgen_core.config import load_mcp_manifest
from nexgen_core.deposit_env import is_here, is_secret_candidate
from nexgen_core.i18n import t
from nexgen_core.memory import local as memory_local
from nexgen_core.paths import (
    antigravity_config,
    antigravity_configs,
    claude_config,
    claude_desktop_config,
    codex_config,
)
from nexgen_core.renderer import McpRenderer
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.spaces import node as spaces_node


def _orphans_allowlist(manifest_path: Path) -> set[str]:
    """Names the user declared as legitimate outside-the-manifest entries.

    Read from the manifest's own `orphans_allowlist` key, because the
    manifest is the one canonical declaration the vault carries: an allow
    decision belongs next to the declarations it exempts. An entry is either
    a bare server name (exempt on every CLI) or `cli:name` (exempt on that
    CLI only). Anything malformed is ignored with a warning, never fatal:
    an allowlist must not become a second way to break the manifest.
    """
    try:
        data = load_mcp_manifest(manifest_path)
    except Exception:  # noqa: BLE001 - check failure is reported, never raises
        return set()
    return _allowlist_from_raw(data.get("raw"), manifest_path)


# ---- Manifest validity -----------------------------------------------------

def check_mcp_manifest(manifest_path: Path) -> CheckOutcome:
    """Check that mcp/manifest.yaml exists and is valid."""
    if not manifest_path.is_file():
        return CheckOutcome(
            id="mcp.manifest_present",
            severity=Severity.BROKEN,
            message=t("The MCP manifest '{manifest_path}' does not exist.", manifest_path=manifest_path),
            action=t("Create or restore mcp/manifest.yaml from the templates."),
        )

    try:
        data = load_mcp_manifest(manifest_path, strict=True)
        server_count = len(data.get("servers", {}))
        return CheckOutcome(
            id="mcp.manifest_valid",
            severity=Severity.OK,
            message=t("MCP manifest valid with {count} servers declared", count=server_count),
        )
    except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
        return CheckOutcome(
            id="mcp.manifest_valid",
            severity=Severity.BROKEN,
            message=t("The MCP manifest contains errors: {error}", error=exc),
            action=t("Fix the syntax of mcp/manifest.yaml."),
        )


# ---- Orphans (configured outside the manifest) -----------------------------------

def _orphan_groups(
    renderer: McpRenderer, cli_paths: dict[str, Path], allowed: set[str]
) -> tuple[list[str], list[str], int]:
    """Classifies what the rendered configs hold outside the manifest.

    Two groups, never mixed: `orphan_parts` are entries someone added by hand
    (the person's decision), `debris_parts` are entries this engine retired and
    that a later render removes. Both come with the config's path; the third
    value counts the entries the allowlist already acknowledged.
    """
    orphan_parts: list[str] = []
    debris_parts: list[str] = []
    ignored_count = 0
    for cli, path in cli_paths.items():
        if not path.is_file():
            continue  # never launched: nothing rendered, nothing to report
        error, expected, rendered = expected_and_rendered(renderer, cli, path)
        if error:
            continue  # the rendered-configs check already reports unreadable configs
        spec = CLI_RENDER_SPECS[cli]
        # Env-gated manifest servers are never orphans, whoever runs the check.
        norm_expected = {spec.normalize(name) for name in expected | renderer.env_gated_server_names(cli)}
        retired = {spec.normalize(name) for name in renderer.retired_server_names()}
        debris: list[str] = []
        visible: list[str] = []
        for name in sorted(rendered - norm_expected):
            if spec.normalize(name) in retired:
                # A tombstone, or a name this engine declared and the manifest
                # no longer does: the next render deletes it, nobody adopts it.
                debris.append(name)
                continue
            # Codex renders section names with underscores; the allowlist
            # speaks the manifest's names. Both spellings match, plus the
            # bare form (exempt on every CLI).
            variants = {name, name.replace("-", "_"), name.replace("_", "-")}
            if any(v in allowed or f"{cli}:{v}" in allowed for v in variants):
                ignored_count += 1
                continue
            visible.append(name)
        if debris:
            debris_parts.append(f"{cli} ({path}): {', '.join(debris)}")
        if visible:
            orphan_parts.append(f"{cli} ({path}): {', '.join(visible)}")
    return orphan_parts, debris_parts, ignored_count


def _orphans_outcome(orphan_parts: list[str], debris_parts: list[str]) -> CheckOutcome | None:
    """The verdict for what the manifest does not declare, or None when there is nothing."""
    if debris_parts and orphan_parts:
        return CheckOutcome(
            id="mcp.orphans",
            severity=Severity.WARN,
            message=t(
                "MCP entries outside the manifest: {retired} were retired by the engine, {orphans} were added by hand.",
                retired="; ".join(debris_parts),
                orphans="; ".join(orphan_parts),
            ),
            action=t("Adopt only the hand-added ones with 'nexgen import --from <cli>' or declare them in mcp/manifest.yaml; the next 'nexgen sync' removes the retired entries."),
        )
    if debris_parts:
        return CheckOutcome(
            id="mcp.orphans",
            severity=Severity.WARN,
            message=t("MCP entries the engine retired are still configured: {parts}", parts="; ".join(debris_parts)),
            action=t("No action needed: they are engine debris, and the next 'nexgen sync' removes them."),
        )
    if orphan_parts:
        return CheckOutcome(
            id="mcp.orphans",
            severity=Severity.WARN,
            message=t("MCP servers configured outside the manifest (kept, never removed): {parts}", parts="; ".join(orphan_parts)),
            action=t("Adopt them with 'nexgen import --from <cli>' or declare them in mcp/manifest.yaml; add them to orphans_allowlist if they are legitimate."),
        )
    return None


def check_mcp_orphans(vault_data: Path, home: Path) -> CheckOutcome:
    """Servers configured in a CLI but not declared in the manifest.

    WARN-only by design, and split by who owns the entry. One someone added by
    hand is preserved by every render and surfaced with the config's path: a
    legitimate one goes into the manifest's `orphans_allowlist`, not into a
    memory of things to ignore. One this engine retired (`retired_servers`,
    or a name it declared and the manifest no longer does) is engine debris
    that the next `nexgen sync` removes, so it is reported as that and never
    offered for adoption.
    """
    renderer = McpRenderer(vault_data=vault_data, home=home)
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    allowed = _orphans_allowlist(manifest_path)

    cli_paths = {
        "claude": claude_config(home),
        "claude-desktop": claude_desktop_config(home),
        "antigravity": next(
            (p for p in antigravity_configs(home) if p.is_file()),
            antigravity_config(home),
        ),
        "codex": codex_config(home),
        "opencode": renderer.opencode_config_path(),
    }

    orphan_parts, debris_parts, ignored_count = _orphan_groups(renderer, cli_paths, allowed)
    outcome = _orphans_outcome(orphan_parts, debris_parts)
    if outcome is not None:
        return outcome
    if ignored_count:
        return CheckOutcome(
            id="mcp.orphans",
            severity=Severity.OK,
            message=t("No unacknowledged MCP orphans ({count} allowlisted)", count=ignored_count),
        )
    return CheckOutcome(
        id="mcp.orphans",
        severity=Severity.OK,
        message=t("No MCP servers configured outside the manifest"),
    )


# ---- Unresolved secret references ------------------------------------------------

_EXACT_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _raw_ref_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    if isinstance(value, dict):
        return [v for v in value.values() if isinstance(v, str)]
    return []


def check_mcp_unresolved_refs(vault_data: Path, home: Path) -> CheckOutcome:
    """${NAME} references this machine has neither in its environment nor in its deposit.

    The renderer expands them against the process environment and falls
    back to an empty string, so a server whose secret was skipped at
    absorb time would fail obscurely at runtime. WARN-only: the fix is to
    wire the value (`nexgen secret set`, which also writes the machine's file), and the
    check's job is to name it instead of letting the 401 surprise.
    """
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    try:
        servers = spaces_node.allowed(load_mcp_manifest(manifest_path).get("servers", {}) or {}, manifest_path)
    except Exception:  # noqa: BLE001 - the manifest check already reports an unreadable manifest
        return CheckOutcome(
            id="mcp.unresolved_refs",
            severity=Severity.UNDETERMINED,
            message=t("The MCP manifest could not be read, so secret references were not checked."),
        )
    missing: list[str] = []
    for name, srv in memory_local.without_replaced(servers, home).items():
        if not isinstance(srv, dict) or srv.get("enabled") is False:
            continue
        texts: list[str] = []
        for key in ("command", "url", "args", "env"):
            texts.extend(_raw_ref_strings(srv.get(key)))
        blob = " ".join(texts)
        if "<hidden>" in blob:
            missing.append(t("{name}: <hidden> placeholder never replaced by hand", name=name))
        for var in sorted(set(_EXACT_REF_RE.findall(blob))):
            if is_secret_candidate(var) and not is_here(var):
                missing.append(f"{name}: {var}")
    if missing:
        return CheckOutcome(
            id="mcp.unresolved_refs",
            severity=Severity.WARN,
            message=t("MCP servers reference secrets this machine does not provide: {parts}",
                      parts="; ".join(sorted(missing))),
            action=t("At this machine's keyboard, run 'nexgen secret set <NAME>' for each (add --this-host to keep it for this machine only)."),
        )
    return CheckOutcome(
        id="mcp.unresolved_refs",
        severity=Severity.OK,
        message=t("Every secret reference in the manifest resolves on this machine"),
    )
