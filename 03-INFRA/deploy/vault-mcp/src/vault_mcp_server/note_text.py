"""Note text model: the parsed shape of a note and the pure functions that read it.

Frontmatter, title, tags, links, ATX sections, lookup keys, path prefixes and the
compare-and-swap hash. Nothing here touches the disk index or the access policy.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

NOTE_EXTENSIONS = {".md", ".markdown", ".mdown", ".mdx"}


WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


TAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9/_-]+)")


HEADING_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)


FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


NON_WORD_RE = re.compile(r"[^a-z0-9]+")


FENCED_BLOCK_RE = re.compile(r"^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\1`*\s*$", re.DOTALL | re.MULTILINE)


ATX_HEADING_LINE_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$")


ATX_CLOSING_HASHES_RE = re.compile(r"[ \t]+#+$")


FENCE_LINE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


SECTION_HEADING_ARG_RE = re.compile(r"(#{1,6})\s+(\S.*)$")


@dataclass(frozen=True, slots=True)
class NoteRecord:
    abs_path: Path
    rel_path: str
    title: str
    body: str
    full_content: str
    content_hash: str
    size_bytes: int
    modified_at: str
    truncated: bool
    tags: tuple[str, ...]
    raw_links: tuple[str, ...]


def _links_outside_fences(text: str) -> tuple[str, ...]:
    return _extract_links(FENCED_BLOCK_RE.sub("", text))


@dataclass(frozen=True, slots=True)
class NoteSection:
    heading: str
    text: str
    level: int
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class VaultIndex:
    records: tuple[NoteRecord, ...]
    by_relative_lower: dict[str, NoteRecord]
    by_absolute_lower: dict[str, NoteRecord]
    by_lookup: dict[str, tuple[NoteRecord, ...]]


def _normalize_lookup(value: str) -> str:
    lowered = value.lower().strip()
    lowered = lowered.removesuffix(".md")
    lowered = lowered.removesuffix(".markdown")
    lowered = lowered.removesuffix(".mdown")
    lowered = lowered.removesuffix(".mdx")
    return NON_WORD_RE.sub(" ", lowered).strip()


def _normalize_prefix(value: str) -> str:
    return value.replace("\\", "/").strip().lstrip("./").lstrip("/").lower()


def _prefix_matches(rel_path: str, prefix: str) -> bool:
    normalized_path = rel_path.replace("\\", "/").strip().lower()
    normalized_prefix = _normalize_prefix(prefix)
    if not normalized_prefix:
        return False
    return normalized_path == normalized_prefix or normalized_path.startswith(normalized_prefix)


def _read_text(path: Path, max_bytes: int) -> tuple[str, bool]:
    with path.open("rb") as handle:
        raw_bytes = handle.read(max_bytes + 1)
    truncated = len(raw_bytes) > max_bytes
    text = raw_bytes[:max_bytes].decode("utf-8", errors="ignore")
    return text, truncated


def _read_limit(max_chars: int | None) -> int:
    """The character budget of one read: the caller's, or the safe default."""
    if max_chars is None:
        return DEFAULT_READ_CHARS
    return max(1, max_chars)


def _cut_text(text: str, limit: int) -> tuple[str, bool]:
    """`text` within `limit` characters, and whether anything was left out."""
    if len(text) <= limit:
        return text, False
    return text[:limit], True


def _hash_text(text: str) -> str:
    """The compare-and-swap token for a note, or for one section of it.

    Hashed with CRLF folded to LF, the canonical form the engine's own
    `hash_bytes` uses (`nexgen_core/vault/gate.py`; this container cannot import
    it). The index hashes a note as it sits on disk, where Windows keeps CRLF,
    while `update_note`/`update_section` read the same file through Python's
    newline translation, so hashing the raw text refused every read-then-update
    on a multi-line note. A note that already uses LF hashes as it did before.
    """
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _strip_frontmatter(text: str) -> tuple[str, str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return "", text
    return match.group(1), text[match.end() :]


def _extract_title(text: str, path: Path) -> str:
    _, content = _strip_frontmatter(text)
    heading_match = HEADING_RE.search(content)
    if heading_match:
        return heading_match.group(1).strip()

    for line in content.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:120]

    return path.stem


def _extract_tags(text: str) -> tuple[str, ...]:
    frontmatter, content = _strip_frontmatter(text)
    tags: set[str] = set()

    for tag in TAG_RE.findall(content):
        tags.add(tag.strip().lower())

    tag_line_match = re.search(r"(?mi)^tags:\s*(.+)$", frontmatter)
    if tag_line_match:
        raw_tags = tag_line_match.group(1).strip().strip("[]")
        for tag in raw_tags.split(","):
            cleaned = tag.strip().strip("'\"").lower()
            if cleaned:
                tags.add(cleaned)

    return tuple(sorted(tags))


def _extract_links(text: str) -> tuple[str, ...]:
    links: list[str] = []

    for match in WIKILINK_RE.findall(text):
        target = match.split("|", 1)[0].split("#", 1)[0].strip()
        if target:
            links.append(target)

    for match in MARKDOWN_LINK_RE.findall(text):
        target = match.strip()
        if "://" in target or target.startswith(("mailto:", "#")):
            continue
        target = target.split("#", 1)[0].split("?", 1)[0].strip()
        if target:
            links.append(target)

    deduplicated: list[str] = []
    seen: set[str] = set()
    for link in links:
        key = link.lower()
        if key in seen:
            continue
        seen.add(key)
        deduplicated.append(link)
    return tuple(deduplicated)


def _parse_sections(full_text: str) -> tuple[NoteSection, ...]:
    """Split a note into ATX-heading sections.

    Frontmatter is never a section, a heading-looking line inside a fenced
    code block is never a boundary, and a section's span runs from its
    heading line up to the next heading of the same or a shallower level
    (deeper subsections stay inside their parent's span).
    """

    offset = 0
    frontmatter = FRONTMATTER_RE.match(full_text)
    if frontmatter:
        offset = frontmatter.end()

    headings: list[tuple[int, int, str]] = []
    fence_marker: str | None = None
    position = offset
    for line in full_text[offset:].splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        fence = FENCE_LINE_RE.match(stripped)
        if fence_marker is not None:
            if (
                fence
                and fence.group(1)[0] == fence_marker[0]
                and len(fence.group(1)) >= len(fence_marker)
                and not fence.group(2).strip()
            ):
                fence_marker = None
        elif fence:
            fence_marker = fence.group(1)
        else:
            heading = ATX_HEADING_LINE_RE.match(stripped)
            if heading:
                text = ATX_CLOSING_HASHES_RE.sub("", heading.group(2)).strip()
                headings.append((position, len(heading.group(1)), text))
        position += len(line)

    sections: list[NoteSection] = []
    for index, (start, level, text) in enumerate(headings):
        end = len(full_text)
        for next_start, next_level, _ in headings[index + 1 :]:
            if next_level <= level:
                end = next_start
                break
        sections.append(
            NoteSection(
                heading=f"{'#' * level} {text}",
                text=text,
                level=level,
                start=start,
                end=end,
            )
        )
    return tuple(sections)


def _match_section(sections: tuple[NoteSection, ...], section_heading: str) -> NoteSection:
    cleaned = " ".join(section_heading.strip().split())
    if not cleaned:
        raise ValueError("section_heading cannot be empty")

    level: int | None = None
    target = cleaned
    qualified = SECTION_HEADING_ARG_RE.fullmatch(cleaned)
    if qualified:
        level = len(qualified.group(1))
        target = qualified.group(2)

    def _norm(value: str) -> str:
        return " ".join(value.split())

    candidates = [
        section
        for section in sections
        if _norm(section.text) == _norm(target) and (level is None or section.level == level)
    ]

    if not candidates:
        available = ", ".join(section.heading for section in sections[:20])
        raise ValueError(
            f"Section not found: {section_heading!r}. Available headings: {available}. "
            "Pass one of these as section_heading, exactly as read_note's `sections` list spells it."
        )
    if len(candidates) > 1:
        if level is None and len({section.level for section in candidates}) > 1:
            options = ", ".join(section.heading for section in candidates[:5])
            raise ValueError(
                f"Ambiguous section heading {section_heading!r} ({options}). "
                "Qualify the level, e.g. '## title'."
            )
        raise ValueError(
            f"Heading {candidates[0].heading!r} appears {len(candidates)} times; "
            "section-level editing needs a unique heading. Use update_note instead."
        )
    return candidates[0]


#: How much note text one `read_note` returns before it says how to read the
#: rest. A module constant so the promise has an address: the tool description
#: names the same number, and a model that pays for a note twice because the
#: client truncated it is a round trip the vault could have avoided.
DEFAULT_READ_CHARS = 40000
