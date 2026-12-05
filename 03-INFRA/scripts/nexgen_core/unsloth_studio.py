"""Unsloth Studio: the local harness's own database, aligned as data.

nexgen: one-job reason="the three edits Studio needs from this engine live in one module, so the guard cycle calls one function instead of spellings that drift"
One job: keep Unsloth Studio pointed at this engine -- one managed chat preset
carrying the compact local bootstrap, and the two MCP endpoints (`lazy-mcp`,
`vault-library`) -- by editing the app's own `studio.db` with parameterized
SQL, and touching nothing the person created.

Why it exists: Studio is a desktop app with no hook surface and no config file
this layer may own. Its settings are rows. A sync cycle that skipped them left
a local model reading no policy at all, so the same engine that writes every
other runtime's pointer also writes these three rows.

What it refuses to do: create the database (its absence means Studio is not
installed on this machine), rewrite presets other than the managed one, change
`activePreset` or the per-model parameter maps, and echo a URL or a token in a
returned action. A database it cannot read is reported, never "repaired".
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from nexgen_core.action_notes import WARN
from nexgen_core.i18n import t

logger = logging.getLogger(__name__)

#: The one preset this engine owns. Everything else on the list is the person's.
PRESET_NAME = "Nexgen Local"

#: The row in `chat_settings` that holds the preset list.
PRESET_KEY = "customPresets"

#: The gateway the local harness speaks to, and the Vault reader behind it.
LAZY_MCP_NAME = "lazy-mcp"
VAULT_LIBRARY_NAME = "vault-library"


def studio_db_path(home: Path) -> Path:
    """Where Unsloth Studio keeps its state: one owner for the path."""
    return home / ".unsloth" / "studio" / "studio.db"


def align_unsloth_studio(runner) -> list[str]:
    """Aligns Studio's preset and MCP rows when the app is installed here.

    No database means no Studio: nothing is created, because an empty file left
    where the app looks for its state would be this engine inventing an install.
    A database that cannot be read is reported and left exactly as it was.
    """
    db = studio_db_path(runner.home)
    if not db.is_file():
        return []
    bootstrap = _bootstrap_text(runner)
    try:
        con = sqlite3.connect(db, timeout=5)
    except sqlite3.Error as exc:
        logger.warning("unsloth studio: cannot open %s (%s)", db, exc)
        return [_untouched(exc)]
    try:
        actions = _align_rows(con, runner, bootstrap)
        con.commit()
    except sqlite3.Error as exc:
        con.rollback()
        logger.warning("unsloth studio: alignment failed on %s (%s)", db, exc)
        return [_untouched(exc)]
    finally:
        con.close()
    return actions


def _untouched(exc: Exception) -> str:
    """The one action a failed alignment returns: the reason, never the data."""
    return WARN + t("Unsloth Studio: database left untouched ({error})", error=exc)


def _align_rows(con: sqlite3.Connection, runner, bootstrap: str | None) -> list[str]:
    """The whole edit, in the two tables Studio reads at startup."""
    actions: list[str] = []
    if _has_table(con, "chat_settings"):
        actions.extend(_align_preset(con, bootstrap))
    if _has_table(con, "mcp_servers"):
        actions.extend(_align_mcp_servers(con, runner))
    return actions


def _align_preset(con: sqlite3.Connection, bootstrap: str | None) -> list[str]:
    """Adds or refreshes the one managed preset, leaving every other entry alone."""
    if bootstrap is None:
        return [WARN + t("Unsloth Studio: LOCAL-BOOTSTRAP.md not found, preset untouched")]
    try:
        row = con.execute(
            "SELECT value_json FROM chat_settings WHERE key = ?", (PRESET_KEY,)
        ).fetchone()
        presets = json.loads(row[0]) if row else []
    except (sqlite3.Error, ValueError) as exc:
        logger.warning("unsloth studio: customPresets unreadable (%s)", exc)
        return [WARN + t("Unsloth Studio: custom presets unreadable, preset untouched")]
    if not isinstance(presets, list):
        logger.warning("unsloth studio: customPresets is not a list")
        return [WARN + t("Unsloth Studio: custom presets unreadable, preset untouched")]
    if not _set_managed_preset(presets, bootstrap):
        return []
    _write_setting(con, PRESET_KEY, json.dumps(presets))
    return [t("Unsloth Studio: preset {name} aligned", name=PRESET_NAME)]


def _set_managed_preset(presets: list, bootstrap: str) -> bool:
    """Points the managed preset's system prompt at the bootstrap; True if it moved."""
    for preset in presets:
        if isinstance(preset, dict) and preset.get("name") == PRESET_NAME:
            params = preset.get("params")
            if not isinstance(params, dict):
                params = {}
                preset["params"] = params
            if params.get("systemPrompt") == bootstrap:
                return False
            params["systemPrompt"] = bootstrap
            return True
    presets.append({"name": PRESET_NAME, "params": {"systemPrompt": bootstrap}})
    return True


def _write_setting(con: sqlite3.Connection, key: str, value: str) -> None:
    """One upsert for a settings row, so the key exists or its value moves."""
    con.execute(
        "INSERT INTO chat_settings (key, value_json, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
        "updated_at = excluded.updated_at",
        (key, value, _now()),
    )


def _align_mcp_servers(con: sqlite3.Connection, runner) -> list[str]:
    """Registers the gateway always, the Vault reader only when this host declares it."""
    actions: list[str] = []
    url, headers = _lazy_mcp_endpoint(runner)
    if _upsert_server(con, LAZY_MCP_NAME, url, headers):
        actions.append(t("Unsloth Studio: MCP server {name} registered", name=LAZY_MCP_NAME))
    vault = _vault_library_endpoint()
    if vault is not None and _upsert_server(con, VAULT_LIBRARY_NAME, vault[0], vault[1]):
        actions.append(t("Unsloth Studio: MCP server {name} registered", name=VAULT_LIBRARY_NAME))
    return actions


def _lazy_mcp_endpoint(runner) -> tuple[str, str]:
    """How Studio launches the gateway, and the two variables it must see."""
    interpreter = "python" if os.name == "nt" else "python3"
    script = runner.engine_root / "agent-universal-layer" / "mcp" / "lazy-mcp.py"
    headers = {"AGENT_VAULT_DATA": str(runner.vault_data), "LAZY_MCP_CLI": "opencode"}
    return f"{interpreter} {script}", json.dumps(headers)


def _vault_library_endpoint() -> tuple[str, str | None] | None:
    """The Vault reader this host configured, if any: URL plus optional bearer.

    A URL ending in `/mcp` is refused: it names the bare endpoint instead of the
    scoped one the server publishes, and registering it would look aligned while
    every call failed. The token never leaves this function except into the row.
    """
    url = os.environ.get("VAULT_LIBRARY_URL", "").strip()
    if not url or url.endswith("/mcp"):
        return None
    token = os.environ.get("VAULT_MCP_TOKEN", "").strip()
    headers = json.dumps({"Authorization": f"Bearer {token}"}) if token else None
    return url, headers


def _upsert_server(con: sqlite3.Connection, name: str, url: str, headers: str | None) -> bool:
    """Creates the server row once, then keeps it current; True if anything moved.

    `id` and `created_at` belong to the row, so an existing registration keeps
    them: Studio lists a server by its id, and a new id would read as a second one.
    """
    row = con.execute(
        "SELECT id, url, headers_json, is_enabled FROM mcp_servers WHERE display_name = ?",
        (name,),
    ).fetchone()
    now = _now()
    if row is None:
        con.execute(
            "INSERT INTO mcp_servers "
            "(id, display_name, url, headers_json, is_enabled, use_oauth, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, 0, ?, ?)",
            (uuid.uuid4().hex[:16], name, url, headers, now, now),
        )
        return True
    server_id, current_url, current_headers, enabled = row
    if current_url == url and current_headers == headers and enabled == 1:
        return False
    con.execute(
        "UPDATE mcp_servers SET url = ?, headers_json = ?, is_enabled = 1, updated_at = ? "
        "WHERE id = ?",
        (url, headers, now, server_id),
    )
    return True


def _has_table(con: sqlite3.Connection, name: str) -> bool:
    """Whether Studio's schema in this database carries `name` at all."""
    row = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def _bootstrap_text(runner) -> str | None:
    """The compact local bootstrap: the Vault's copy first, the checkout's second.

    Both are the same canonical file; the order only decides which one a machine
    that has both reads, and the Vault wins because it is the one that gets edited.
    """
    candidates = (
        runner.vault_data / "03-INFRA" / "agent-universal-layer" / "instructions" / "LOCAL-BOOTSTRAP.md",
        runner.engine_root / "agent-universal-layer" / "instructions" / "LOCAL-BOOTSTRAP.md",
    )
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("unsloth studio: cannot read %s (%s)", candidate, exc)
    return None


def _now() -> str:
    """Studio's own timestamp shape: UTC, microseconds, explicit offset."""
    return datetime.now(timezone.utc).isoformat()
