"""The variables this computer hands to the programs it starts, read where they are kept.

One job: look them up, read-only. Standard library only: the installer asks before the engine's
dependencies exist.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core.paths import resolve_home


def environment_d_values(config_home: Path) -> dict[str, str]:
    """The variables `~/.config/environment.d/*.conf` declares, later files winning.

    systemd reads them for the user's session, and `lazy-mcp` resolves a manifest entry's
    declared credentials from the same files. A token here is one the machine hands to the
    processes it starts after login, so a shell that predates the file is not a missing token.
    Same parsing as `lazy_env.machine_environment`: `KEY=VALUE`, comments and blanks skipped,
    quotes stripped.
    """
    values: dict[str, str] = {}
    directory = config_home / "environment.d"
    try:
        files = sorted(directory.glob("*.conf"))
    except OSError:  # nexgen: allow reason="a machine with no environment.d declares no session variables, and nothing was claimed about it"
        return values
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:  # nexgen: allow reason="an unreadable session file declares nothing, and the next file still counts"
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, value = stripped.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value:
                values[key] = value
    return values


def windows_environment(name: str) -> str:
    """A variable Windows keeps for the user or the machine, from the Environment keys.

    `setx` writes there and does not reach a process that is already running, so a doctor
    started from an agent, a service or an old shell is not looking at the environment the
    next login will get: without this a working machine is reported broken. Read-only.
    """
    try:
        import winreg
    except ImportError:  # nexgen: allow reason="a system without winreg has no registry to read, and nothing was claimed about it"
        return ""
    for hive, subkey in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _kind = winreg.QueryValueEx(key, name)
        except OSError:  # nexgen: allow reason="a machine without that registry key declares no variable, and nothing was claimed about it"
            continue
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def machine_gives(name: str, home: Path | None) -> bool:
    """Whether the machine hands this variable to the processes it starts from now on."""
    if os.name == "nt":
        return bool(windows_environment(name))
    return bool(environment_d_values(resolve_home(home) / ".config").get(name))
