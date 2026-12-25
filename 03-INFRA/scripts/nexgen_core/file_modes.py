"""The permissions a person's file had before the engine first wrote it.

One job: note them before the first change and give them back at uninstall. The engine narrows a configuration it
writes to 0600, because it may carry tokens, and nothing else remembers what it was: the safety copies are 0600 too.
POSIX only; Windows has no such bits.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from nexgen_core.paths import is_inside, resolve_home, resolve_state_dir

#: What the engine leaves a file at. A file at anything else was set by the person since, and stays.
ENGINE_MODE = 0o600


def _record(home: Path) -> Path:
    return resolve_state_dir(home) / "nexgen" / "file-modes.json"


def _load(home: Path) -> dict:
    try:
        data = json.loads(_record(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no readable record means no file has a mode to give back"
        return {}
    return data if isinstance(data, dict) else {}


def remember(path: Path) -> None:
    """Notes the mode of a file of this home, the first time only; an OSError is the caller's to report."""
    home = resolve_home()
    if os.name == "nt" or not path.is_file() or not is_inside(path, home):
        return
    known, key = _load(home), str(path.absolute())
    if key in known:
        return
    known[key] = stat.S_IMODE(path.stat().st_mode)
    from nexgen_core.files import atomic_write_text  # `files` imports this module

    atomic_write_text(_record(home), json.dumps(known, indent=1) + "\n")


def give_back(paths: list[Path], home: Path) -> None:
    """Puts each file that is still at the engine's mode back to the one it had."""
    if os.name == "nt":
        return
    known = _load(home)
    for path in paths:
        mode = known.get(str(path.absolute()))
        if isinstance(mode, int) and path.is_file() and not path.is_symlink() and stat.S_IMODE(path.stat().st_mode) == ENGINE_MODE:
            os.chmod(path, mode & 0o777)
