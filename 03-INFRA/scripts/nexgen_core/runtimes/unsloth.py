"""Unsloth Studio adapter: the app's installed footprint, and no hook to register.

Studio is a desktop application, not a CLI with a configuration file this layer
may own: it has no guardrail extension point, so `install_guardrail` returns
`None` exactly like the other adapters. Its settings are aligned as database rows
by `nexgen_core.unsloth_studio`, which is the caller's phase, not this file's.

What this adapter exists for is the one question the rest of the cycle must not
guess: is Studio actually on this machine? The signals are the app's own -- its
database, the llama.cpp build it manages, or a launcher on the PATH -- never a
file this engine created.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core.runtimes.base import Runtime
from nexgen_core.unsloth_studio import studio_db_path


class UnslothRuntime(Runtime):
    """The Unsloth Studio adapter."""

    name = "unsloth"

    def is_installed(self, home: Path) -> bool:
        """Whether Studio left its own footprint in this home or on this PATH.

        `~/.unsloth/studio/studio.db` is written the first time the app starts,
        `~/.unsloth/llama.cpp` is the build Studio downloads and manages, and
        `unsloth` on the PATH is the CLI installer. Any one of them is Studio;
        the aligned database is not, because this engine writes that file.
        """
        if studio_db_path(home).is_file():
            return True
        if (home / ".unsloth" / "llama.cpp").exists():
            return True
        return bool(shutil.which("unsloth"))

    def install_guardrail(
        self, home: Path, hook_source: Path, engine_hooks_dir: Path
    ) -> str | None:
        """Studio has no guardrail extension point: a registration nobody can prove is worse than none."""
        del home, hook_source, engine_hooks_dir
        return None
