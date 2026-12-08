"""A variable every program started on this computer from now on receives.

One job: set and look for the server's address under its variable name. Only addresses
pass through here: a token is typed at the keyboard into the secrets deposit, never written
by this module. Under `NEXGEN_DISABLE_HOST_MUTATIONS` nothing of the real system changes.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_home

#: Linux and macOS: the file systemd reads for the person's session.
CONF_NAME = "50-nexgen-memory.conf"


def conf_path(home: Path | None = None) -> Path:
    """The person's own session folder, the one the doctor reads. Never the caller's `XDG_CONFIG_HOME`:
    a service may point it elsewhere, and the person's session would not see what is written there."""
    return resolve_home(home) / ".config" / "environment.d" / CONF_NAME


def persist(name: str, value: str, home: Path | None = None) -> bool:
    """Sets `name` for this process and for later sessions; False when a person has to do the second part."""
    os.environ[name] = value
    if os.name != "nt":
        path = conf_path(home)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, f"# Written by 'nexgen init'.\n{name}={value}\n")
        return True
    from nexgen_core.scheduler import host_mutations_disabled

    if host_mutations_disabled():
        return False
    from nexgen_core.processes import no_window_kwargs

    done = subprocess.run(
        ["setx", name, value], capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30, check=False, **no_window_kwargs(),
    )
    return done.returncode == 0


def visible(name: str, home: Path | None = None) -> bool:
    """Whether this process has it, or the computer hands it to the programs it starts."""
    if os.environ.get(name):
        return True
    from nexgen_core.checks.security_checks import _machine_gives

    return _machine_gives(name, home)
