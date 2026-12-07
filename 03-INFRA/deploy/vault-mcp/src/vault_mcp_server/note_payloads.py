"""The payloads of a note read: the whole note, or one section, cut to a character budget."""

from __future__ import annotations

from typing import Any

from .note_text import (
    DEFAULT_READ_CHARS,
    NoteRecord,
    _cut_text,
    _hash_text,
    _match_section,
    _parse_sections,
)


def note_payload(record: NoteRecord, limit: int = DEFAULT_READ_CHARS) -> dict[str, Any]:
    """The whole note, cut at `limit` characters together with the way to read the rest.

    A note that fits answers exactly the payload it answered before the
    budget existed: the cut keys appear only when something was left out.
    """
    # Truncated reads would hash spans that do not exist on disk; those
    # notes fall back to whole-note update_note.
    sections = (
        []
        if record.truncated
        else [
            {
                "heading": section.heading,
                "level": section.level,
                "content_hash": _hash_text(record.full_content[section.start : section.end]),
            }
            for section in _parse_sections(record.full_content)
        ]
    )
    payload = {
        "path": record.rel_path,
        "title": record.title,
        "tags": list(record.tags),
        "size_bytes": record.size_bytes,
        "modified_at": record.modified_at,
        "truncated": record.truncated,
        "content": record.body,
        "full_content": record.full_content,
        "content_hash": record.content_hash,
        "sections": sections,
    }
    content, content_cut = _cut_text(record.body, limit)
    full_content, full_cut = _cut_text(record.full_content, limit)
    if not (content_cut or full_cut):
        return payload
    payload.update(
        {
            "content": content,
            "full_content": full_content,
            "content_truncated": True,
            "returned_chars": len(full_content),
            "total_chars": len(record.full_content),
            "next_step": (
                f"content is cut at {len(full_content)} of {len(record.full_content)} characters: "
                "call read_note with section='## <heading from `sections`>' to read one section at a "
                "time (each carries its content_hash), or pass a larger max_chars."
            ),
        }
    )
    return payload


def section_payload(
    record: NoteRecord, section_heading: str, limit: int = DEFAULT_READ_CHARS
) -> dict[str, Any]:
    """One ATX-heading section, with the hash `update_section` compares against."""
    if record.truncated:
        raise ValueError(
            f"{record.rel_path} is larger than MAX_NOTE_BYTES and is read partially, so its sections "
            "cannot be addressed. Read it whole, or use update_note."
        )
    section = _match_section(_parse_sections(record.full_content), section_heading)
    span = record.full_content[section.start : section.end]
    content, cut = _cut_text(span, limit)
    payload: dict[str, Any] = {
        "path": record.rel_path,
        "title": record.title,
        "tags": list(record.tags),
        "size_bytes": record.size_bytes,
        "modified_at": record.modified_at,
        "section": section.heading,
        "section_level": section.level,
        "content": content,
        # The hash of the WHOLE section, cut or not: update_section replaces
        # the section, so a partial read must not produce a partial token.
        "content_hash": _hash_text(span),
    }
    if cut:
        payload.update(
            {
                "content_truncated": True,
                "returned_chars": len(content),
                "total_chars": len(span),
                "next_step": (
                    f"section is cut at {len(content)} of {len(span)} characters: pass a larger "
                    "max_chars. The content_hash covers the whole section, so update_section applies."
                ),
            }
        )
    return payload
