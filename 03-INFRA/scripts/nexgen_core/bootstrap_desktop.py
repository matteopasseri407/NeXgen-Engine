"""Claude Desktop orphan detection and review-stub helpers for bootstrap.

Split out of ``bootstrap.py`` so live desktop-config parsing, secret-reference
scanning, and stub printing live in one focused module; ``bootstrap.py``
re-exports every name here so existing callers and tests keep working.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

#: A bare ${NAME} reference in an absorbed entry: the value must come from
#: the store. A ${NAME:-default} carries its own fallback and needs nothing.
_EXACT_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _display_name(name: str) -> str:
    """A live server name safe to print: JSON keys can carry anything,
    including ANSI escapes left by a third-party extension installer."""
    return re.sub(r"[^\x20-\x7e]", "?", name)


def _read_desktop_servers(home: Path | None = None) -> dict[str, Any] | None:
    """The app's live server table, or None when absent or unreadable.

    The one reader for the install path: detection and stubs share it, so
    they can never disagree about which file they read.
    """
    try:
        from nexgen_core.paths import claude_desktop_config

        data = json.loads(claude_desktop_config(resolve_home(home)).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="absent or malformed desktop config means no servers to read"
        return None
    if not isinstance(data, dict):
        return {}
    live = data.get("mcpServers", {})
    return dict(live) if isinstance(live, dict) else {}


def desktop_app_orphans(root: Path, home: Path | None = None) -> list[str]:
    """Live Claude Desktop app servers missing from the vault manifest.

    Read-only: an absent, malformed, or non-object app config means none,
    never an error. An unreadable manifest means every live server counts,
    because claiming "already absorbed" without reading the manifest would
    be the quiet wrong.
    """
    live = _read_desktop_servers(home)
    if not live:
        return []
    names = set(live)
    manifest = root / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    try:
        from nexgen_core.config import load_mcp_manifest

        declared = set(load_mcp_manifest(manifest).get("servers", {}))
    except Exception:  # noqa: BLE001 - unreadable manifest: everything live is new
        return sorted(names)
    return sorted(names - declared)


def _adopted_entries(names: list[str], live: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Adopted stubs for the named live servers, skipping invalid ones.

    Shared by the printed stubs and the wiring step so both work on the
    same transformation and the referenced names coincide by construction.
    """
    from nexgen_core import renderer_cli

    adopted: dict[str, dict[str, Any]] = {}
    for name in names:
        if name not in live:
            continue
        entry = renderer_cli._adopt_entry("claude-desktop", live[name])
        if renderer_cli._validate_stub_entry(name, entry) is not None:
            continue
        adopted[name] = entry
    return adopted


def print_desktop_stubs(names: list[str], home: Path | None = None) -> dict[str, dict[str, Any]]:
    """Review stubs for live Desktop-app servers, printed, never applied.

    Applying during the install would write manifest entries the user has
    not reviewed; the stubs below go under 'servers:' by hand, or with
    'nexgen import --from claude-desktop --apply'. A stub targets the
    Claude CLI (the Desktop renderer resolves from there); opting it into
    the app itself is a separate manual 'desktop_allow: true' with
    'readonly: true', or 'desktop_allow: write' for a server that writes.
    """
    from nexgen_core import renderer_cli

    live = _read_desktop_servers(home)
    if not live:
        print("  " + t("the Desktop config is gone: nothing to absorb."))
        return {}
    adopted = _adopted_entries(names, live)
    skipped_names = [n for n in names if n in live and n not in adopted]
    for name in skipped_names:
        print("  " + t("skipping {name}: refused by validation.", name=_display_name(name)))
    stubs = []
    for name in sorted(adopted):
        stubs.append(renderer_cli._emit_manifest_stub(name, adopted[name]))
    if not stubs:
        print("  " + t("nothing left to absorb."))
        return adopted
    print("  " + t("manifest.yaml STUB below -- review it, adjust it, then place it under 'servers:'."))
    print(
        "  "
        + t(
            "Opting a server into the Desktop app itself is a separate manual "
            "'desktop_allow: true' with 'readonly: true', or 'desktop_allow: write' "
            "for a server that writes."
        )
    )
    print("servers:")
    for stub in stubs:
        print(stub)
    print("  " + t("Or run 'nexgen import --from claude-desktop --apply' to add them (backup + re-validation)."))
    return adopted


def _referenced_secret_names(live: dict[str, Any]) -> dict[str, list[str]]:
    """${NAME} references per adopted server, scanning env, args, url and
    command. Only exact references count: defaulted ones resolve alone.

    `live` must be adopted entries (`_adopt_entry`), not the raw Desktop
    config: the app stores literal values, and the ${NAME}s only exist
    after adoption scrubs them. Scanning raw values would find nothing in
    exactly the typical case.
    """
    refs: dict[str, set[str]] = {}
    for server, spec in live.items():
        if not isinstance(spec, dict):
            continue
        texts: list[str] = []
        for key in ("command", "url"):
            value = spec.get(key)
            if isinstance(value, str):
                texts.append(value)
            elif isinstance(value, list):
                texts.extend(v for v in value if isinstance(v, str))
        raw_args = spec.get("args")
        if isinstance(raw_args, str):
            texts.append(raw_args)
        elif isinstance(raw_args, list):
            texts.extend(v for v in raw_args if isinstance(v, str))
        env = spec.get("env")
        if isinstance(env, dict):
            texts.extend(v for v in env.values() if isinstance(v, str))
        for text in texts:
            for name in _EXACT_REF_RE.findall(text):
                refs.setdefault(name, set()).add(server)
    return {name: sorted(servers) for name, servers in refs.items()}


def _masked_servers(adopted: dict[str, dict[str, Any]]) -> list[str]:
    """Adopted servers carrying a <hidden> placeholder: secrets were cut
    out of args or URLs, so no ${NAME} will ever wire them. They need a
    manual fix, and the closing summary must say so instead of letting a
    runtime 401 be the first signal.
    """
    masked = []

    def carries(value: Any) -> bool:
        if isinstance(value, str):
            return "<hidden>" in value
        if isinstance(value, list):
            return any(carries(v) for v in value)
        if isinstance(value, dict):
            return any(carries(v) for v in value.values())
        return False

    for name, entry in adopted.items():
        if carries(entry):
            masked.append(name)
    return sorted(masked)
