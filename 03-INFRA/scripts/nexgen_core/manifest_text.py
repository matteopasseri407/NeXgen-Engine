"""Surgical edits to a manifest's text: find one entry's block without re-serializing the file.

Manifests are hand-written and commented; round-tripping them through a YAML library loses the comments. Callers
that change one field of one entry edit the text inside that entry's block and leave every other byte alone.
"""
from __future__ import annotations

import json
import re


def entry_span(text: str, name: str) -> tuple[int, int] | None:
    """(start, end) offsets of the `  name:` block, or None.

    Manifest entries are two-space-indented maps with deeper-indented bodies; the block runs until a blank line,
    a less-indented line, or the next entry. Anything outside the block (comments, other entries) is never touched.
    The key may be quoted -- `"name":`, as json.dumps writes it and as a stub or a name YAML has to quote does:
    a quoted key is the same entry, not a missing one.
    """
    key = rf"(?:{re.escape(name)}|\"{re.escape(name)}\"|'{re.escape(name)}')"
    match = re.search(rf"^  {key}:[ \t]*(?:#[^\n]*)?\r?\n", text, re.MULTILINE)
    if not match:
        return None
    end = match.end()
    for line in text[end:].splitlines(keepends=True):
        if line.strip() == "" or line.startswith("    ") or re.match(r"^  #", line):
            end += len(line)
        else:
            break
    return match.start(), end


def set_entry_flag(text: str, name: str, key: str, value: bool) -> str | None:
    """The manifest text with one true/false field of one entry set, or None if it cannot be done safely."""
    return _set_field(text, name, key, "true" if value else "false", ("true", "false"))


def set_entry_list(text: str, name: str, key: str, values: list[str], *, quote: bool = True) -> str | None:
    """The manifest text with one list field of one entry set, or None if it cannot be done safely.

    Only that line (and a block-style list beneath it) is replaced: the entry's
    other fields, comments outside it and every other entry keep their bytes.
    A field declared in a shape this writer does not own -- a scalar, a nested
    map -- is refused instead of guessed at, and the caller sends the person to
    edit it by hand. A missing field is inserted at the end of the entry. The
    comment written beside the field stays; `quote=False` writes plain words bare.
    """
    return _set_field(text, name, key, _flow_list(values, quote), ("[",))


def set_entry_word(text: str, name: str, key: str, value: str, known: tuple[str, ...]) -> str | None:
    """The manifest text with one single-word field of one entry set, or None if it holds something else."""
    return _set_field(text, name, key, value, known + tuple(f'"{word}"' for word in known))


def _set_field(text: str, name: str, key: str, rendered: str, owned: tuple[str, ...]) -> str | None:
    """Replace or insert one field of one entry; `owned` is how the value being replaced may start."""
    span = entry_span(text, name)
    if span is None:
        return None
    start, end = span
    lines = text[start:end].splitlines(keepends=True)
    key_re = re.compile(rf"^    {re.escape(key)}:(.*)$")
    for index, line in enumerate(lines):
        match = key_re.match(line.rstrip("\r\n"))
        if not match:
            continue
        old = match.group(1).strip()
        if old and not old.startswith(owned):
            return None
        stop = index + 1
        while stop < len(lines) and lines[stop].startswith("      "):
            stop += 1
        ending = "\r\n" if line.endswith("\r\n") else "\n"
        lines[index:stop] = [f"    {key}: {rendered}{_comment_of(match.group(1))}{ending}"]
        return text[:start] + "".join(lines) + text[end:]
    insert_at = len(lines)
    while insert_at > 1 and (lines[insert_at - 1].strip() == "" or re.match(r"^  #", lines[insert_at - 1])):
        insert_at -= 1
    if not lines[insert_at - 1].endswith(("\n", "\r")):
        lines[insert_at - 1] += "\n"
    lines.insert(insert_at, f"    {key}: {rendered}\n")
    return text[:start] + "".join(lines) + text[end:]


def _comment_of(rest: str) -> str:
    """The comment written after a flow list or a flag (or alone after the key), with the space that sets it apart."""
    found = re.search(r"(?:^|\]|\btrue|\bfalse)[ \t]*(#.*)$", rest)
    return f"  {found.group(1)}" if found else ""


def _flow_list(values: list[str], quote: bool = True) -> str:
    """A YAML flow list of plain strings, quoted the way json.dumps writes them unless a bare word is safe."""
    return "[" + ", ".join(value if not quote and _bare(value) else json.dumps(value, ensure_ascii=False)
                           for value in values) + "]"


def _bare(value: str) -> bool:
    """Whether YAML reads this word back as the same string without quotes."""
    words = ("y", "n", "yes", "no", "on", "off", "true", "false", "null")
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", value)) and value.lower() not in words


def _delete_span(text: str, name: str) -> tuple[int, int] | None:
    """The entry's bytes to remove, without the blank line or 2-space comment that may introduce the next one."""
    span = entry_span(text, name)
    if span is None:
        return None
    start, end = span
    lines = text[start:end].splitlines(keepends=True)
    while len(lines) > 1 and (lines[-1].strip() == "" or re.match(r"^  #", lines[-1])):
        end -= len(lines.pop())
    return start, end


def delete_entry(text: str, name: str) -> str | None:
    """The manifest text without the `  name:` block, or None if the block is not there.

    The parent block is left loadable when the entry was its last child: a
    `servers:` header with nothing under it is not a map, so it becomes
    `servers: {}` and a trailing comment stays beside it.
    """
    span = _delete_span(text, name)
    if span is None:
        return None
    start, end = span
    parent = _enclosing_block(text[:start])
    if parent is None:
        return None
    new_text = text[:start] + text[end:]
    header = re.search(rf"^({re.escape(parent)}:)([ \t]*(?:#[^\n]*)?)$", new_text, re.MULTILINE)
    if header is None:
        return new_text
    tail = new_text[header.end():]
    next_top = re.search(r"^\S", tail, re.MULTILINE)
    body = tail[: next_top.start()] if next_top else tail
    if any(line.strip() and not line.lstrip().startswith("#") for line in body.splitlines()):
        return new_text
    return new_text[: header.start()] + f"{header.group(1)} {{}}{header.group(2)}" + new_text[header.end():]


def _enclosing_block(head: str) -> str | None:
    """The top-level key whose block contains the next line, or None when it cannot be known."""
    for line in reversed(head.splitlines()):
        match = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(?:#[^\n]*)?$", line)
        if match:
            return match.group(1)
        if line.strip() and not line[0].isspace() and not line.startswith("#"):
            return None
    return None



def insert_entry(text: str, parent: str, entry_lines: list[str]) -> str:
    """The manifest text with one new entry (already indented) added at the end of the `parent:` block.

    Everything else keeps its bytes: comments, other entries, blank lines and the file's line endings. An empty
    `parent: {}` becomes a block, and a manifest with no such block gets one at the end.
    """
    eol = "\r\n" if "\r\n" in text else "\n"
    block = "".join(line + eol for line in entry_lines)
    header = re.search(rf"^{re.escape(parent)}:[ \t]*(\{{\}})?([ \t]*#[^\r\n]*)?[ \t]*\r?$", text, re.MULTILINE)
    if header is None:
        return text + ("" if text.endswith("\n") or not text else eol) + f"{parent}:{eol}" + block
    if header.group(1):
        comment = header.group(2) or ""
        return text[: header.start()] + f"{parent}:{comment}{eol}" + block + text[header.end():].lstrip("\r\n")
    position = header.end() + 1 if text[header.end():header.end() + 1] == "\n" else header.end()
    cursor = position
    for line in text[position:].splitlines(keepends=True):
        if line.strip() and not line[0].isspace():
            break
        cursor += len(line)
        if line.strip():
            position = cursor
    prefix = text[:position]
    if prefix and not prefix.endswith("\n"):
        prefix += eol
    return prefix + block + text[position:]
