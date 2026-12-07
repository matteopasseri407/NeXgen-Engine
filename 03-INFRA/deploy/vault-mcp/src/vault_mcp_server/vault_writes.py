"""Writes: create, append, replace a note or one section, under the access checks and the write lock.

The order inside each tool is the contract: write enabled, then the path
(`_resolve_write_path`, which holds the spaces file and the client's write
space), then the lock, a clean tree and the compare-and-swap hash, then the
atomic file write and the commit.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .note_text import (
    NOTE_EXTENSIONS,
    NoteSection,
    _hash_text,
    _match_section,
    _parse_sections,
    _prefix_matches,
)
from .spaces import SPACES_RELATIVE_PATH


class WritesMixin:
    """The write tools of `VaultService` and the checks they pass through."""

    def create_note(self, note_path: str, content: str, message: str = "") -> dict[str, Any]:
        """Create a new Markdown note and commit it to the vault Git repo."""

        self._assert_write_enabled()
        target_path, rel_path = self._resolve_write_path(note_path)

        with self._write_lock():
            self._ensure_git_clean()
            if target_path.exists():
                raise FileExistsError(f"Note already exists: {rel_path}")
            self._write_note_file(target_path, content)
            result = self._commit_note(rel_path, message or f"vault: create {rel_path}", action="created")
            result["unresolved_links"] = self._link_advisory(content, rel_path)
            return result


    def append_note(self, note_path: str, content: str, message: str = "") -> dict[str, Any]:
        """Append Markdown content to an existing note, or create it if missing, then commit."""

        self._assert_write_enabled()
        target_path, rel_path = self._resolve_write_path(note_path)

        with self._write_lock():
            self._ensure_git_clean()
            previous = target_path.read_text(encoding="utf-8") if target_path.exists() else ""
            old_hash = _hash_text(previous) if previous else None
            clean_append = self._normalize_write_content(content)
            if previous:
                separator = "" if previous.endswith("\n\n") else "\n" if previous.endswith("\n") else "\n\n"
                new_content = f"{previous}{separator}{clean_append}"
            else:
                new_content = clean_append
            self._write_note_file(target_path, new_content, already_validated=True)
            result = self._commit_note(rel_path, message or f"vault: append {rel_path}", action="appended")
            result["old_content_hash"] = old_hash
            result["unresolved_links"] = self._link_advisory(clean_append, rel_path)
            return result


    def update_note(
        self,
        note_ref: str,
        content: str,
        expected_hash: str,
        message: str = "",
    ) -> dict[str, Any]:
        """Replace an existing note only if expected_hash matches the current full content hash."""

        self._assert_write_enabled()
        record = self._resolve_note_ref(note_ref)
        if record is None:
            raise FileNotFoundError(f"Note not found: {note_ref}")
        target_path, rel_path = self._resolve_write_path(record.rel_path)

        with self._write_lock():
            self._ensure_git_clean()
            current = target_path.read_text(encoding="utf-8")
            current_hash = _hash_text(current)
            if expected_hash.strip().lower() != current_hash:
                raise ValueError(
                    f"expected_hash does not match the current content of {rel_path} "
                    "(it changed since you read it, or the hash belongs to another note). "
                    "Call read_note and retry with the content_hash it returns."
                )
            self._write_note_file(target_path, content)
            result = self._commit_note(rel_path, message or f"vault: update {rel_path}", action="updated")
            result["old_content_hash"] = current_hash
            result["unresolved_links"] = self._link_advisory(content, rel_path)
            return result


    def update_section(
        self,
        note_ref: str,
        section_heading: str,
        content: str,
        expected_hash: str,
        message: str = "",
    ) -> dict[str, Any]:
        """Replace exactly one ATX-heading section when expected_hash matches
        that section's current hash (from read_note's `sections`).

        The compare-and-swap is per-section: edits landed elsewhere in the
        note since the read do not invalidate this write.
        """

        self._assert_write_enabled()
        record = self._resolve_note_ref(note_ref)
        target_path, rel_path = self._resolve_write_path(record.rel_path)

        with self._write_lock():
            self._ensure_git_clean()
            current = target_path.read_text(encoding="utf-8")
            sections = _parse_sections(current)
            if not sections:
                raise ValueError(
                    f"Note has no ATX headings to address: {rel_path}. Use update_note instead."
                )
            section = _match_section(sections, section_heading)
            span = current[section.start : section.end]
            span_hash = _hash_text(span)
            if expected_hash.strip().lower() != span_hash:
                raise ValueError(
                    f"expected_hash does not match the current content of section "
                    f"{section.heading!r} in {rel_path}. Call read_note (its `sections` list carries "
                    "one content_hash per heading) and retry with that section's hash."
                )

            new_span = self._validate_section_replacement(content, section)
            if section.end < len(current) and not new_span.endswith("\n\n"):
                new_span += "\n"
            new_content = f"{current[: section.start]}{new_span}{current[section.end :]}"
            self._write_note_file(target_path, new_content)
            result = self._commit_note(
                rel_path,
                message or f"vault: update section {section.text} in {rel_path}",
                action="updated_section",
            )
            result["section"] = section.heading
            result["old_section_hash"] = span_hash
            result["new_section_hash"] = _hash_text(new_span)
            result["unresolved_links"] = self._link_advisory(new_span, rel_path)
            return result


    def _validate_section_replacement(self, content: str, section: NoteSection) -> str:
        normalized = self._normalize_write_content(content)
        inner = _parse_sections(normalized)
        if not inner or normalized[: inner[0].start].strip():
            raise ValueError(
                "Replacement content must start with the section's ATX heading line "
                f"(level {section.level}, e.g. {section.heading!r})."
            )
        if inner[0].level != section.level:
            raise ValueError(
                f"Replacement heading level must stay {section.level} "
                f"(got level {inner[0].level}). Restructuring needs update_note."
            )
        for extra in inner[1:]:
            if extra.level <= section.level:
                raise ValueError(
                    f"Replacement content injects heading {extra.heading!r} at the same "
                    "or a shallower level, which would reshape the note beyond this "
                    "section. Use update_note for structural changes."
                )
        return normalized


    def _assert_write_enabled(self) -> None:
        if not self._settings.write_enabled:
            raise PermissionError(
                "Vault write tools are disabled for this MCP server (VAULT_WRITE_ENABLED is not true). "
                "Nothing was written: use a read tool, or ask the operator to enable writes."
            )


    @contextmanager
    def _write_lock(self):
        uid_suffix = f"-{os.getuid()}" if hasattr(os, "getuid") else f"-{os.environ.get('USERNAME', 'user')}"
        lock_path = Path(tempfile.gettempdir()) / f"vault-write{uid_suffix}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if sys.platform == "win32":
                import msvcrt
                try:
                    if os.fstat(fd).st_size == 0:
                        with contextlib.suppress(OSError):
                            os.write(fd, b"0")
                            os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                except OSError:  # nexgen: allow reason="the lock is best effort when the lock file cannot be taken; the clean-tree check still refuses a concurrent write"
                    pass
                try:
                    yield
                finally:
                    with contextlib.suppress(OSError):
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    with contextlib.suppress(OSError):
                        fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            with contextlib.suppress(OSError):
                os.close(fd)


    def _resolve_write_path(self, note_path: str) -> tuple[Path, str]:
        cleaned = note_path.replace("\\", "/").split("#", 1)[0].split("?", 1)[0].strip()
        if not cleaned:
            raise ValueError("note_path cannot be empty")
        if "\x00" in cleaned:
            raise ValueError("note_path cannot contain null bytes")
        if cleaned.startswith("/"):
            raise ValueError("note_path must be relative to the vault root")

        candidate = Path(cleaned)
        if any(part in {"", ".", ".."} or part.startswith(".") for part in candidate.parts):
            raise ValueError("note_path cannot contain hidden, empty, current, or parent path segments")
        if _prefix_matches(candidate.as_posix(), SPACES_RELATIVE_PATH):
            # The spaces file is the access policy: an administrator changes it from git, never this server.
            # Fixed here rather than in the operator's exclusion list, so no setting can reopen it.
            raise PermissionError(
                f"Writing to this vault path is blocked: {candidate.as_posix()} holds the access rules, which only the "
                "administrator changes, from git. Nothing was written."
            )
        if candidate.suffix:
            if candidate.suffix.lower() not in NOTE_EXTENSIONS:
                raise ValueError("Only Markdown note files can be written")
        else:
            candidate = candidate.with_suffix(".md")

        resolved = (self.root / candidate).resolve()
        try:
            rel_path = resolved.relative_to(self.root).as_posix()
        except ValueError as exc:
            raise ValueError("note_path escapes the vault root") from exc

        blocked_by = [prefix for prefix in self._settings.write_exclude_path_prefixes if _prefix_matches(rel_path, prefix)]
        if blocked_by:
            raise PermissionError(
                f"Writing to this vault path is blocked: {rel_path} (excluded prefix: {', '.join(blocked_by)}). "
                "Nothing was written: choose a path outside that prefix."
            )
        if not self._path_allowed(rel_path):
            raise PermissionError(
                f"Writing to this vault path is not allowed by the server's path filters: {rel_path}. "
                "Nothing was written: choose a path the include prefixes cover."
            )
        if not self._policy.can_write(rel_path):
            raise PermissionError(
                f"This client may not write {rel_path}: it lies outside the spaces the client may write. "
                "Nothing was written: choose a path in a space you may write."
            )

        return resolved, rel_path


    def _normalize_write_content(self, content: str) -> str:
        if "\x00" in content:
            raise ValueError("content cannot contain null bytes")
        encoded = content.encode("utf-8")
        if len(encoded) > self._settings.max_write_bytes:
            raise ValueError(
                f"content is {len(encoded)} bytes, above MAX_WRITE_BYTES "
                f"({self._settings.max_write_bytes}). Nothing was written: split the note, or send the "
                "change in smaller append_note/update_section chunks."
            )
        return content if content.endswith("\n") else f"{content}\n"


    def _refuse_an_escaped_write_target(self, target_path: Path) -> None:
        """Refuses a destination that left the vault between the two checks.

        `_resolve_write_path` checks the parent chain, and `_write_note_file`
        checks it again before the temporary file exists: a directory swapped
        for a symlink in that window would carry both the temporary file and
        the rename outside the root. `os.replace` never follows the final
        component, so only the parent chain can escape, and only a re-check
        after `mkstemp` sees a swap that landed in between.
        """
        if target_path.is_symlink() or target_path.parent.is_symlink():
            raise ValueError("note_path resolves through a symlink; refusing the write")
        for candidate in (target_path.parent.resolve(), target_path.resolve()):
            try:
                candidate.relative_to(self.root)
            except ValueError as exc:
                raise ValueError("note_path escapes the vault root") from exc


    def _write_note_file(self, target_path: Path, content: str, *, already_validated: bool = False) -> None:
        normalized = content if already_validated else self._normalize_write_content(content)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        self._refuse_an_escaped_write_target(target_path)
        # Tmp + rename in the same directory: readers never see a half
        # write, and a crash leaves the old content plus an orphan tmp file
        # instead of a truncated note. os.replace on a symlinked target
        # replaces the link itself, never its destination.
        # This service ships as a standalone container, without nexgen_core.
        # mkstemp exclusively creates a unique private inode; a predictable
        # PID name could follow a stale symlink and overwrite another file.
        old_mode = None
        if os.name != "nt":
            try:
                old_mode = target_path.stat().st_mode & 0o777
            except FileNotFoundError:  # nexgen: allow reason="a new note has no mode to copy"
                pass
        fd, name = tempfile.mkstemp(prefix=f".{target_path.name}.", suffix=".tmp", dir=target_path.parent)
        tmp_path = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(normalized)
                handle.flush()
                os.fsync(handle.fileno())
            if old_mode is not None:
                os.chmod(tmp_path, old_mode)
            # Again, and for the last time, with the temporary file already on
            # disk: the swap this guards against has the whole write to land in,
            # and a refusal here leaves the note untouched and the tmp removed.
            self._refuse_an_escaped_write_target(target_path)
            os.replace(tmp_path, target_path)
        finally:
            tmp_path.unlink(missing_ok=True)
