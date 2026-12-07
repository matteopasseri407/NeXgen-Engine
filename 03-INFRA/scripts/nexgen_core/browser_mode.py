"""Which browser the agent drives on this computer: the person's Chrome, a headless one, or none.

One job: keep this machine's choice in `mcp-state.json` and turn it into the arguments of the `playwright`
server. The manifest is one for every computer and the Playwright Extension needs a Chrome window, so a
server without a screen cannot be served by the manifest alone. Nothing recorded means `extension`: the
manifest runs exactly as written.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.mcp_state import apply_state_overrides, load_mcp_state, save_mcp_state
from nexgen_core.paths import resolve_home, resolve_state_dir

MODES = ("extension", "headless", "off")
KEY = "browser"
SERVER = "playwright"
#: What attaches to a Chrome window, and so goes away without one.
_EXTENSION_ARGS = ("--extension", "--background")


def recorded(home: Path | None = None, state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The choice recorded on this machine, or None when nobody made one."""
    choice = (load_mcp_state(home) if state is None else state).get(KEY)
    return choice if isinstance(choice, dict) and choice.get("mode") in MODES else None


def mode(home: Path | None = None) -> str:
    """The mode this machine runs: `extension` when nothing is recorded."""
    return (recorded(home) or {}).get("mode", "extension")


def profile_dir(home: Path | None = None) -> Path:
    """Where a persistent headless profile keeps its cookies and sign-ins."""
    return resolve_state_dir(home=home) / "browser-profile"


def record(new_mode: str, *, persistent: bool = False, home: Path | None = None) -> None:
    """Write the choice, and create the persistent profile folder private to this user."""
    if persistent:
        profile_dir(home).mkdir(mode=0o700, parents=True, exist_ok=True)
    state = load_mcp_state(home)
    state[KEY] = {"mode": new_mode, **({"persistent": True} if persistent else {})}
    save_mcp_state(state, home)


def runs_extension(server: Any) -> bool:
    """Whether this entry attaches through the extension: the only shape a mode knows how to rewrite."""
    args = server.get("args") if isinstance(server, dict) else None
    return isinstance(args, list) and "--extension" in args


def apply_mode(servers: dict[str, Any], state: dict[str, Any], home: Path | None = None) -> dict[str, Any]:
    """The servers with this machine's browser mode applied; the version pin stays the manifest's own."""
    choice = recorded(home, state)
    server = servers.get(SERVER)
    if choice is None or choice["mode"] == "extension" or not isinstance(server, dict):
        return servers
    if choice["mode"] == "off":
        return {**servers, SERVER: {**server, "enabled": False}}
    if not runs_extension(server):
        return servers
    # `chromium` is Playwright's own build; without it the server looks for an installed Google Chrome.
    profile = ["--user-data-dir", str(profile_dir(home))] if choice.get("persistent") else ["--isolated"]
    kept = [arg for arg in server["args"] if arg not in _EXTENSION_ARGS]
    return {**servers, SERVER: {**server, "args": [*kept, "--headless", "--browser", "chromium", *profile]}}


def declared_server(vault_data: Path) -> dict[str, Any] | None:
    """The `playwright` entry the shared manifest declares, or None."""
    from nexgen_core.config import load_mcp_manifest

    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    if not manifest.is_file():
        return None
    server = load_mcp_manifest(manifest).get("servers", {}).get(SERVER)
    return server if isinstance(server, dict) else None


def install_command(server: dict[str, Any] | None) -> str:
    """The one-time download of Playwright's browser, with the version the manifest pins."""
    package = next((str(a) for a in (server or {}).get("args", []) if str(a).startswith("@playwright/mcp")),
                   "@playwright/mcp")
    return f"npx -y {package} install-browser chromium"


def headless_linux() -> bool:
    """A Linux with neither DISPLAY nor WAYLAND_DISPLAY: no Chrome window can open here."""
    from nexgen_core.checks.desktop_checks import _has_screen

    return sys.platform.startswith("linux") and not _has_screen()


def choose_headless(vault_data: Path, home: Path | None = None) -> str | None:
    """On a Linux without a screen, with no choice made yet, record `headless` and return the line that says so."""
    if not headless_linux() or recorded(home) is not None:
        return None
    server = declared_server(vault_data)
    if server is None or not runs_extension(server):
        return None
    if apply_state_overrides({SERVER: server}, home=home)[SERVER].get("enabled") is False:
        return None
    record("headless", home=home)
    return t("No screen here: the browser now runs headless on this computer ('nexgen browser mode' changes it). "
             "Download it once: {command}", command=install_command(server))


def choose_on_upgrade(vault_data: Path, home: Path | None = None) -> list[str]:
    """The same choice for a machine coming from 3.4.0, told by the launcher 3.4.0 left and this sync removes."""
    from nexgen_core.shims import _is_engine_launcher

    old = resolve_home(home) / ".local" / "bin" / "agent-chrome"
    if not (old.is_file() and _is_engine_launcher(old)):
        return []
    line = choose_headless(vault_data, home)
    return [line] if line else []
