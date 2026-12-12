# nexgen: one-job reason="tell a Unix user how to expose the installed command without editing their shell files"
"""Give a shell-specific PATH line after installing commands outside PATH."""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

IS_WINDOWS = os.name == "nt"


def path_setup_note(environ: dict[str, str] | None = None) -> str:
    """Return the exact shell startup line when ~/.local/bin is not on PATH."""
    env = os.environ if environ is None else environ
    if IS_WINDOWS and not env.get("SHELL"):
        return ""
    configured_home = env.get("NEXGEN_HOME") or env.get("HOME") or env.get("USERPROFILE")
    home = Path(configured_home) if configured_home else resolve_home()
    local_bin = home / ".local" / "bin"
    path_entries = {Path(value).expanduser() for value in env.get("PATH", "").split(os.pathsep) if value}
    if local_bin in path_entries:
        return ""

    shell = env.get("SHELL", "").replace("\\", "/").rsplit("/", 1)[-1].casefold().removesuffix(".exe")
    if shell == "fish":
        config, command = "~/.config/fish/config.fish", 'fish_add_path "$HOME/.local/bin"'
    elif shell in {"tcsh", "csh"}:
        config, command = "~/.tcshrc", 'setenv PATH "$HOME/.local/bin:$PATH"'
    elif shell == "zsh":
        config, command = "~/.zshrc", 'export PATH="$HOME/.local/bin:$PATH"'
    elif shell in {"sh", "dash"}:
        config, command = "~/.profile", 'export PATH="$HOME/.local/bin:$PATH"'
    elif shell == "bash":
        config, command = "~/.bashrc", 'export PATH="$HOME/.local/bin:$PATH"'
    else:
        config, command = "~/.profile", 'export PATH="$HOME/.local/bin:$PATH"'
    return t(
        "To use nexgen in a new shell, add this line to {config}: {command}",
        config=config,
        command=command,
    )
