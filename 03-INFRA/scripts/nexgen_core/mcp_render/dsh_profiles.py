"""The DeepSeek Harness profiles the engine serves, and how each one mounts MCP servers.

A profile is an ordered stack of bundles under the person's own `cordis.patch.yml`. Two shapes matter here, both
read from the installed 0.2.2 package (`dsh --profile <name> --dump-config`):

- `desktop` and `web` mount `mcp-manager`; a patch entry on it replaces its whole `servers` table.
- `acp` (what Orca starts for a chat), `sdk` and `headless` mount no manager. A patch can still insert rows, so
  each server becomes one `dsh-mcp-client` row. `headless` also switches the credential store off, so a secret is
  read from the launch environment by name; the others resolve `${credential:NAME}` through their store.

`sdk-minimal` owns a complete tree without `dsh-base`, so it is not served. A profile the harness has not created
yet has no patch file and is served at the first sync after it does.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from nexgen_core.i18n import t
from nexgen_core.mcp_render import merge_entry
from nexgen_core.paths import dsh_profile_patch

#: Profile -> how its servers are mounted: `manager`, `templates` (client rows with credential templates)
#: or `environment` (client rows that read the launch environment).
PROFILE_MODES: dict[str, str] = {
    "desktop": "manager", "web": "manager", "acp": "templates", "sdk": "templates", "headless": "environment",
}

CLIENT = "@deepseek-ai/dsh-mcp-client"
ROW_PREFIX = "nexgen-mcp-"
_JS_TAG = "tag:yaml.org,2002:js"

#: The keys of a client row's config this renderer writes; any other key the person adds stays.
_OWNED_KEYS = frozenset({
    "serverName", "transport", "command", "args", "env", "url", "headers",
    "startupTimeoutMs", "toolCallTimeoutMs", "expandTemplates",
})
_KEY_ORDER = (
    "serverName", "transport", "command", "args", "url", "headers", "env",
    "startupTimeoutMs", "toolCallTimeoutMs", "expandTemplates",
)
_SERVER_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")
_CREDENTIAL = re.compile(r"\$\{credential:([A-Za-z_][A-Za-z0-9_]*)\}")


class JsExpr(str):
    """A `!!js` scalar: the harness evaluates it when it composes the profile."""


class _Loader(yaml.SafeLoader):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Loader.add_constructor(_JS_TAG, lambda loader, node: JsExpr(loader.construct_scalar(node)))
_Dumper.add_representer(JsExpr, lambda dumper, data: dumper.represent_scalar(_JS_TAG, str(data)))


def load_yaml(text: str) -> Any:
    """A patch's data, with the harness's own `!!js` expressions kept as expressions."""
    return yaml.load(text, Loader=_Loader)  # noqa: S506 - a SafeLoader subclass that only adds one scalar tag


def dump_yaml(data: Any) -> str:
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000)


def served_patches(home: Path) -> list[tuple[str, Path]]:
    """The patch files of the served profiles that exist on this machine, in a fixed order."""
    found = []
    for profile in PROFILE_MODES:
        patch = dsh_profile_patch(home, profile)
        if patch.is_file():
            found.append((profile, patch))
    return found


def profile_note(home: Path) -> str | None:
    """One line for `plan`: the profiles served on this machine and the ones the harness has not created yet."""
    from nexgen_core.runtimes.dsh import DshRuntime

    if not DshRuntime().is_installed(home):
        return None
    served = [profile for profile, _patch in served_patches(home)]
    missing = [profile for profile in PROFILE_MODES if profile not in served]
    note = t("served: {served}", served=", ".join(served) or t("none"))
    if missing:
        note += "; " + t("not created yet: {missing} (served at the first sync after the harness creates them)", missing=", ".join(missing))
    return note + "; " + t("sdk-minimal owns a complete tree of its own and is not served")


def _from_environment(value: Any) -> Any:
    """A `${credential:NAME}` template as the expression that reads NAME from the launch environment."""
    if not isinstance(value, str) or not _CREDENTIAL.search(value):
        return value
    whole = _CREDENTIAL.fullmatch(value)
    if whole:
        return JsExpr(f'process.env.{whole.group(1)} ?? ""')
    inner = _CREDENTIAL.sub(lambda m: '${process.env.' + m.group(1) + ' ?? ""}', value)
    return JsExpr(f"`{inner}`")


def _row_config(name: str, entry: dict[str, Any], mode: str) -> dict[str, Any]:
    config: dict[str, Any] = {"serverName": name, **{k: v for k, v in entry.items() if k != "enabled"}}
    if mode == "environment":
        for key in ("env", "headers"):
            if isinstance(config.get(key), dict):
                config[key] = {k: _from_environment(v) for k, v in config[key].items()}
    else:
        config["expandTemplates"] = True
    return {key: config[key] for key in _KEY_ORDER if key in config}


def _row_name(row: Any) -> str | None:
    config = row.get("config") if isinstance(row, dict) else None
    name = config.get("serverName") if isinstance(config, dict) else None
    return name if isinstance(name, str) else None


def _owned(row: Any) -> bool:
    return isinstance(row, dict) and str(row.get("id", "")).startswith(ROW_PREFIX)


def server_rows(entries: list[Any]) -> dict[str, dict[str, Any]]:
    """The client rows this engine owns in a patch, by server name."""
    found: dict[str, dict[str, Any]] = {}
    for entry in entries:
        rows = entry.get("insert") if isinstance(entry, dict) else None
        for row in rows if isinstance(rows, list) else []:
            if _owned(row) and _row_name(row):
                found[_row_name(row)] = row
    return found


def static_entries(entries: list[Any], servers: dict[str, dict[str, Any]], mode: str) -> list[Any]:
    """The patch with the engine's client rows as one `insert` entry, kept where it already was."""
    previous = server_rows(entries)
    rows = []
    for name, entry in servers.items():
        if not _SERVER_NAME.fullmatch(name):
            continue
        row = previous.get(name) or {}
        config = merge_entry(row.get("config"), _row_config(name, entry, mode), _OWNED_KEYS)
        ordered = {key: config[key] for key in _KEY_ORDER if key in config}
        ordered.update({key: value for key, value in config.items() if key not in ordered})
        rows.append({**row, "id": ROW_PREFIX + name, "name": CLIENT, "config": ordered})
    block = {"insert": rows}
    kept: list[Any] = []
    placed = not rows
    for entry in entries:
        inserted = entry.get("insert") if isinstance(entry, dict) else None
        if not isinstance(inserted, list) or not any(_owned(row) for row in inserted):
            kept.append(entry)
            continue
        if not placed:
            kept.append(block)
            placed = True
        foreign = [row for row in inserted if not _owned(row)]
        if foreign:
            kept.append({**entry, "insert": foreign})
    if not placed:
        kept.append(block)
    return kept


def server_table(entries: list[Any]) -> dict[str, Any]:
    """The server table of the rows this engine owns, by server name, for the drift checks."""
    return {name: row.get("config") for name, row in server_rows(entries).items()}
