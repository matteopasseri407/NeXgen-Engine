"""Takes the 3.x update notice out of shell startup files.

One job: 3.x appended four lines to bash, zsh, fish and PowerShell profiles that now start the engine at every
new shell for nothing. Only that exact block goes, after a copy; every other byte of the person's file stays,
and a block they changed is theirs.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nexgen_core.files import atomic_write_text, backup_file
from nexgen_core.i18n import t

#: The start of the marker comment, and the one command the block ran.
HEADER = "# NeXgen Engine update notice (managed:"
COMMAND = "  nexgen tool update-notifier --shell-check"
#: The line that opens each shell's block, and the line that closes it.
BLOCKS = {
    "if [[ $- == *i* ]] && command -v nexgen >/dev/null 2>&1; then": "fi",
    "if status is-interactive; and command -v nexgen >/dev/null 2>&1": "end",
    "if ($Host.Name -eq 'ConsoleHost' -and (Get-Command nexgen -ErrorAction SilentlyContinue)) {": "}",
}
_BOM = "﻿"


def profiles(home: Path) -> list[Path]:
    """The startup files 3.x wrote to."""
    config = home / ".config"
    return [home / ".bashrc", home / ".zshrc", config / "fish" / "config.fish",
            config / "powershell" / "Microsoft.PowerShell_profile.ps1"]


def read(path: Path) -> str | None:
    """The file as it is, line endings included; None when it is not there or not UTF-8 (3.x wrote neither)."""
    try:
        return path.read_bytes().decode("utf-8")
    except (FileNotFoundError, IsADirectoryError, UnicodeDecodeError):  # nexgen: allow reason="3.x only appended to a UTF-8 file it could read: there is no block to find here"
        return None


def without_hook(text: str) -> str:
    """`text` minus every intact block."""
    lines = text.splitlines(keepends=True)
    kept: list[str] = []
    index = 0
    while index < len(lines):
        block = [line.rstrip("\r\n") for line in lines[index:index + 4]]
        if (len(block) == 4 and block[0].lstrip(_BOM).startswith(HEADER) and block[1] in BLOCKS
                and block[2] == COMMAND and block[3] == BLOCKS[block[1]]):
            # The PowerShell block was appended with an empty line of its own above it.
            if BLOCKS[block[1]] == "}" and kept and not kept[-1].strip():
                kept.pop()
            if block[0].startswith(_BOM):
                kept.append(_BOM)
            index += 4
            continue
        kept.append(lines[index])
        index += 1
    return "".join(kept)


def retire(home: Path, log: Callable[[str], None]) -> None:
    """Rewrites only the profiles that carry the block."""
    for path in profiles(home):
        text = read(path)
        if text is None:
            continue
        cleaned = without_hook(text)
        if cleaned == text:
            continue
        backup_file(path, tag="shell-hook")
        # `resolve` so a profile linked from a dotfiles folder stays a link.
        atomic_write_text(path.resolve(), cleaned, newline="")
        log(t("Removed the old update notice from {path} (a copy of the file is beside it)", path=path))
