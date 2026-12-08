"""What this machine says `nexgen orca clean` must leave alone.

nexgen: one-job reason="read the machine's keep list and say whether a path or a command line is on it"
One job: read `~/.config/nexgen/clean-keep.txt`, one entry per line (`#` starts a comment
line). An entry is a folder, which also covers what is inside it, or a piece of a command
line. The listing and `--apply` ask the same question here.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core.paths import resolve_home


def keep_file(home: Path | None = None) -> Path:
    return resolve_home(home) / ".config" / "nexgen" / "clean-keep.txt"


def _plain(text: str) -> str:
    """Forward slashes and, on Windows, one case: the same path is spelled in several ways."""
    text = text.replace("\\", "/")
    return text.casefold() if os.name == "nt" else text


def load(home: Path | None = None) -> tuple[str, ...]:
    """The entries, or none when there is no file. A file that cannot be read raises OSError."""
    try:
        lines = keep_file(home).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except FileNotFoundError:  # nexgen: allow reason="no keep list is the ordinary case"
        return ()
    entries = []
    for line in lines:
        entry = line.strip()
        if entry and not entry.startswith("#"):
            if entry.startswith("~"):
                entry = str(resolve_home(home)) + entry[1:]
            entries.append(_plain(entry).rstrip("/") or "/")
    return tuple(entries)


def covers(entries: tuple[str, ...], *texts: str) -> bool:
    """Whether one entry is a piece of one of these paths or command lines."""
    plain = [_plain(text) for text in texts if text]
    return any(entry in text for entry in entries for text in plain)
