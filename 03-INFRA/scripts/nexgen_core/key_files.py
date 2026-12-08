"""One private file per key that a program must read for itself: `~/.config/nexgen/key-files/<NAME>`.

One job: hand a key to a program the engine does not start. Orca starts the OpenCode of a bot with its
own environment, where the deposit's variables are not; OpenCode reads `{file:...}` in its config, so
the bot's file names this one and never holds the value. The folder is the current user's only, outside
the Vault and every repository, and it follows the deposit: a key that changes or goes away does here too.
"""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from nexgen_core import deposit_env
from nexgen_core.files import atomic_write_text
from nexgen_core.secrets_store import acl


def folder() -> Path:
    """Beside the deposit's runtime file, which holds the same values."""
    return deposit_env.deposit_path().parent / "key-files"


def path_for(name: str) -> Path:
    return folder() / name


def reference(name: str) -> str:
    """What an OpenCode config holds instead of the value."""
    return "{file:" + path_for(name).as_posix() + "}"


def holds(name: str) -> bool:
    """Whether the file carries the value the deposit has now."""
    value = deposit_env.read_deposit().get(name)
    try:
        return bool(value) and path_for(name).read_text(encoding="utf-8") == value
    except OSError:  # nexgen: allow reason="no file means no program can read the key"
        return False


def refresh(names: Iterable[str]) -> list[str]:
    """Write each named key the deposit holds, drop the files of those it no longer does; ACL warnings."""
    held = deposit_env.read_deposit()
    warnings: list[str] = []
    for name in sorted(set(names)):
        target = path_for(name)
        if not held.get(name):
            target.unlink(missing_ok=True)
            continue
        if holds(name):
            continue
        folder().mkdir(parents=True, exist_ok=True)
        folder().chmod(0o700)
        warnings += acl.restrict(folder())
        atomic_write_text(target, held[name], preserve_mode=False)
        target.chmod(0o600)
        warnings += acl.restrict(target)
    return warnings
