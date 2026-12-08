"""The engine's Orca panel: what this install ships, and whether Orca runs that version or an older one.

One job: compare the plugin folder's manifest with what `orca plugin list` reports, for `nexgen orca plan`
and the doctor alike. Read-only: installing a plugin is the person's approval, never the engine's.
"""
from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import NamedTuple

from nexgen_core.paths import resolve_engine_root
from nexgen_core.update_channel import ChannelError, version_tuple

#: Where the plugin folder sits next to the engine's `03-INFRA`, and the manifest that names it.
PLUGIN_DIRNAME = "orca-plugin"
PLUGIN_MANIFEST = "orca-plugin.json"


class Shipped(NamedTuple):
    folder: Path
    plugin_id: str
    version: str

    @property
    def command(self) -> str:
        """The folder install with this machine's own path, runnable as printed."""
        return shlex.join(["orca", "plugin", "install", self.folder.as_posix()])


class Installed(NamedTuple):
    present: bool
    older: str | None  #: the version Orca runs, only when it is older than the shipped one


def shipped(folder: Path | None) -> Shipped | None:
    """What the plugin's own manifest declares, or None when the folder or the manifest is not there."""
    if folder is None:
        return None
    try:
        manifest = json.loads((folder / PLUGIN_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="a missing or broken manifest means there is no plugin to install from here"
        return None
    plugin_id = manifest.get("id") if isinstance(manifest, dict) else None
    if not isinstance(plugin_id, str) or not plugin_id:
        return None
    return Shipped(folder, plugin_id, str(manifest.get("version") or ""))


def own() -> Shipped | None:
    """The panel this install ships."""
    return shipped(resolve_engine_root().parent / PLUGIN_DIRNAME)


def is_panel(key: str, panel: Shipped) -> bool:
    """Orca keys a plugin `<publisher>.<id>` (a folder install is `local.<id>`), so the id decides, not the publisher."""
    return panel.plugin_id in (key, key.partition(".")[2])


def _version(value: object) -> tuple[int, int, int] | None:
    try:
        return version_tuple(str(value or ""))
    except ChannelError:  # nexgen: allow reason="a version that cannot be read is not evidence of an older panel"
        return None


def installed(plugins: list, panel: Shipped) -> Installed:
    """With more than one copy listed, the newest one counts."""
    versions = [str(p.get("version") or "") for p in plugins if isinstance(p, dict)
                and is_panel(str(p.get("pluginKey", "")), panel)]
    if not versions:
        return Installed(False, None)
    parsed, ours = [_version(v) for v in versions], _version(panel.version)
    if ours is None or any(v is None or v >= ours for v in parsed):
        return Installed(True, None)
    return Installed(True, ".".join(str(part) for part in max(parsed)))
