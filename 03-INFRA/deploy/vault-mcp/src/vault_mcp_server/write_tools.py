"""The write tools the server publishes when writes are enabled.

One job: declare `create_note`, `append_note`, `update_note` and `update_section` and hand each call to the
vault service.
Every tool takes an optional `bot`: the name the caller declares for itself, recorded in the commit as
`Agent:`. It is a note for the reader of the history. The verified name is the computer's, from its token.
"""
from __future__ import annotations

from typing import Any

from .clients import declaring
from .tool_support import _note_ref_for_tool, _tool_errors


def register(mcp, vault, MUTATING) -> None:
    _register_write_primary(mcp, vault, MUTATING)
    _register_write_updates(mcp, vault, MUTATING)


def _register_write_primary(mcp, vault, MUTATING):
    @mcp.tool(annotations=MUTATING)
    @_tool_errors
    def create_note(
        content: str,
        note_path: str | None = None,
        note_ref: str | None = None,
        path: str | None = None,
        relative_path: str | None = None,
        message: str = "",
        bot: str | None = None,
    ) -> dict[str, Any]:
        """Create a new Markdown note and commit it to Git. Refuses to overwrite existing notes. Takes the note's relative path under `note_path` or the same names as read_note. `bot`: your own name, recorded as declared."""

        with declaring(bot):
            return vault.create_note(
                note_path=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                message=message,
            )

    @mcp.tool(annotations=MUTATING)
    @_tool_errors
    def append_note(
        content: str,
        note_path: str | None = None,
        note_ref: str | None = None,
        path: str | None = None,
        relative_path: str | None = None,
        message: str = "",
        bot: str | None = None,
    ) -> dict[str, Any]:
        """Append Markdown content to a note, or create it if missing, then commit it to Git. Takes the note under `note_path` or the same names as read_note. `bot`: your own name, recorded as declared."""

        with declaring(bot):
            return vault.append_note(
                note_path=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                message=message,
            )


def _register_write_updates(mcp, vault, MUTATING):
    @mcp.tool(annotations=MUTATING)
    @_tool_errors
    def update_note(
        content: str,
        expected_hash: str,
        note_ref: str | None = None,
        path: str | None = None,
        note_path: str | None = None,
        relative_path: str | None = None,
        message: str = "",
        bot: str | None = None,
    ) -> dict[str, Any]:
        """Replace an existing note only when expected_hash matches the current full content hash. Takes the same reference names as read_note, and the heading as `section_heading` or, as read_note names it, `section`. `bot`: your own name, recorded as declared."""

        with declaring(bot):
            return vault.update_note(
                note_ref=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                content=content,
                expected_hash=expected_hash,
                message=message,
            )

    @mcp.tool(annotations=MUTATING)
    @_tool_errors
    def update_section(
        content: str,
        expected_hash: str,
        section_heading: str | None = None,
        section: str | None = None,
        note_ref: str | None = None,
        path: str | None = None,
        note_path: str | None = None,
        relative_path: str | None = None,
        message: str = "",
        bot: str | None = None,
    ) -> dict[str, Any]:
        """Replace ONE section of a note (its ATX heading plus body and subsections) when expected_hash matches that section's current hash from read_note's `sections`. Prefer this over update_note for surgical edits: smaller diffs, and concurrent edits to other sections stay valid. Takes the same reference names as read_note, and the heading as `section_heading` or, as read_note names it, `section`. `bot`: your own name, recorded as declared."""

        with declaring(bot):
            return vault.update_section(
                note_ref=_note_ref_for_tool(
                    note_ref=note_ref, path=path, note_path=note_path, relative_path=relative_path
                ),
                section_heading=_section_for_tool(section_heading, section),
                content=content,
                expected_hash=expected_hash,
                message=message,
            )


def _section_for_tool(section_heading: str | None, section: str | None) -> str:
    """`update_section` takes the heading under read_note's name too.

    read_note calls it `section` and update_section `section_heading`, and a model
    that has just read a section reuses the name it saw: that call used to fail
    validation (seen in practice). Both name the same thing; two different values
    are refused rather than guessed between.
    """
    if section_heading and section and section_heading != section:
        raise ValueError("section_heading and section name different sections: pass one")
    heading = section_heading or section
    if not heading:
        raise ValueError("update_section needs the section's heading: pass section_heading (or section)")
    return heading
