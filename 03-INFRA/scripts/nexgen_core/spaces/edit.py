"""Write `spaces.yaml` line by line: comments and format stay, and an invalid file never reaches the disk.

One job: change one entry of one top-level block of the text, then swap the file in under a lock, with a backup,
after the registry reader accepted the new text. The surgery inside an entry is `manifest_text`'s, the same tool
the MCP manifest commands use, applied to one block so a space and a role of the same name are never confused.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from nexgen_core import manifest_text
from nexgen_core.files import atomic_write_text, backup_file
from nexgen_core.i18n import t
from nexgen_core.spaces import reader


class ChangeError(Exception):
    """A change that cannot be made; `remedy` says what to do instead."""

    def __init__(self, message: str, remedy: str):
        super().__init__(message)
        self.remedy = remedy


def _block(text: str, parent: str) -> tuple[int, int]:
    """(start, end) of the top-level `parent:` block, header included."""
    header = re.search(rf"^{parent}:[^\n]*(?:\n|$)", text, re.MULTILINE)
    if header is None:
        return len(text), len(text)
    after = re.search(r"^[A-Za-z_]", text[header.end():], re.MULTILINE)
    return header.start(), header.end() + after.start() if after else len(text)


def _in_block(text: str, parent: str, change: Callable[[str], str | None]) -> str:
    start, end = _block(text, parent)
    new = change(text[start:end])
    if new is None:
        raise ChangeError(t("This part of spaces.yaml is not written in a form the command can edit."),
                          t("Edit spaces.yaml by hand, then run 'nexgen doctor'."))
    return text[:start] + new + text[end:]


def set_computers(text: str, space: str, key: str, values: list[str]) -> str:
    """One list of computers of one space."""
    return _in_block(text, "spaces", lambda block: manifest_text.set_entry_list(block, space, key, values, quote=False))


def add_space(text: str, lines: list[str]) -> str:
    return manifest_text.insert_entry(text, "spaces", lines)


def remove_space(text: str, space: str) -> str:
    return _in_block(text, "spaces", lambda block: manifest_text.delete_entry(block, space))


def _role_value(role: str | list[str] | None) -> str | None:
    """Keep one role scalar and encode multiple roles as a YAML flow list."""
    if role is None or role == []:
        return None
    if isinstance(role, str):
        return role
    return role[0] if len(role) == 1 else f"[{', '.join(role)}]"


def assign(text: str, computer: str, role: str | list[str] | None) -> str:
    """Set one computer's legacy scalar or multi-role list under `nodes:`."""
    line_re = re.compile(
        rf"^(  {re.escape(computer)}:[ \t]*)(\[[^\]\r\n]*\]|[^ \t#\r\n]+)([ \t]*(?:\#[^\r\n]*)?\r?\n?)",
        re.MULTILINE | re.IGNORECASE)
    start, end = _block(text, "nodes")
    block = text[start:end]
    if line_re.search(block):
        value = _role_value(role)
        new = line_re.sub("" if value is None else lambda match: f"{match.group(1)}{value}{match.group(3)}", block, count=1)
        return text[:start] + new + text[end:]
    if role is None:
        raise ChangeError(t("The line of '{computer}' under 'nodes:' cannot be edited.", computer=computer),
                          t("Edit spaces.yaml by hand, then run 'nexgen doctor'."))
    value = _role_value(role)
    if value is None:
        return text
    return manifest_text.insert_entry(text, "nodes", [f"  {computer}: {value}"])


def read_text(path: Path) -> str:
    """The file's text with its own line endings."""
    return path.read_bytes().decode("utf-8-sig")


def write(path: Path, change: Callable[[str], str], *, state_dir: Path, dry_run: bool) -> tuple[str, str]:
    """(old text, new text) of one change; written unless it is a dry run or changes nothing."""
    from nexgen_core.lock import HostLock

    lock = HostLock(lock_path=state_dir / "spaces-registry.lock", timeout=30, command_name="spaces-registry-write")
    lock.acquire()
    try:
        old = read_text(path) if path.is_file() else ""
        new = change(old)
        if new != old:
            reader.parse(new, path)
            if not dry_run:
                path.parent.mkdir(parents=True, exist_ok=True)
                if old:
                    backup_file(path, tag="spaces")
                atomic_write_text(path, new, newline="")
        return old, new
    finally:
        lock.release()
