from __future__ import annotations

import contextlib
import difflib
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .access import AccessPolicy
from .config import Settings
from .spaces import SPACES_RELATIVE_PATH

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


# Structural-map semantics, kept deliberately identical to vault-map.py:
# generated indexes link everything (never rescue orphans, never inflate
# hubs), infrastructure/export markdown is not a knowledge note, archived
# notes are deliberately parked, and fenced code is quotation.
MAP_NON_NOTE_PREFIXES = ("01-ME/cv-artifacts/", "03-INFRA/agent-universal-layer/")
MAP_GENERATED_SOURCES = {"99-INDEX/note-index.md"}
MAP_ORPHAN_EXEMPT = {"00-START-HERE.md"} | MAP_GENERATED_SOURCES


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


def _closest_paths(index: VaultIndex, note_ref: str, limit: int = 3) -> list[str]:
    """The note paths closest to a reference that matched nothing.

    A model that mistypes a path or remembers an old name needs the nearest
    real one, not a refusal: this is what turns "NotFound" into one retry
    that works.
    """
    records = index.records
    by_lower = {record.rel_path.lower(): record.rel_path for record in records}
    close = difflib.get_close_matches(note_ref.strip().lower(), list(by_lower), n=limit, cutoff=0.5)
    if close:
        return [by_lower[name] for name in close]
    # A close string is not the only signal: the reference may carry a word
    # of the path the caller meant ("agent-self" for 03-INFRA/agent-self.md).
    words = [word for word in _normalize_lookup(Path(note_ref).stem).split() if len(word) > 3]
    return [record.rel_path for record in records if any(word in record.rel_path.lower() for word in words)][:limit]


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


_REDACTED = "[redacted]"

#: How much note text one `read_note` returns before it says how to read the
#: rest. A module constant so the promise has an address: the tool description
#: names the same number, and a model that pays for a note twice because the
#: client truncated it is a round trip the vault could have avoided.
DEFAULT_READ_CHARS = 40000

#: How much of a note a search snippet may carry. A module constant so the
#: property ("orientation, not fidelity") has an address, not just a number.
SNIPPET_SIZE = 200


def _make_snippet(text: str, query: str, terms: list[str], size: int = SNIPPET_SIZE) -> str:
    lowered = text.lower()
    needle = query.lower()
    index = lowered.find(needle) if needle else -1
    if index < 0:
        for term in terms:
            index = lowered.find(term)
            if index >= 0:
                break
    if index < 0:
        snippet = text[:size]
        return _redact_snippet(snippet.strip())

    start = max(0, index - size // 3)
    end = min(len(text), start + size)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return _redact_snippet(snippet)


#: Snippet redaction. A snippet is orientation, not fidelity: whatever
#: matches a secret shape is masked before it leaves the server. Narrow on
#: labelled assignments (token = ..., Bearer ...), key/credential blocks,
#: and long high-entropy runs; ordinary prose never matches any of these.
_REDACT_PATTERNS = (
    re.compile(
        r"(?i)\b(token|secret|password|passwd|api[_-]?key|access[_-]?key|"
        r"authorization|bearer)\b(\s*[:=]\s*)(\"[^\"]*\"|\S+)"
    ),
    re.compile(r"(?i)\bbearer\s+\S+"),
    re.compile(r"-----BEGIN [A-Z0-9 ]+-----.*?-----END [A-Z0-9 ]+-----", re.DOTALL),
    re.compile(r"\bAGE-SECRET-KEY-[A-Z0-9]{20,}\b"),
    # MIRROR of nexgen_core.secret_shapes.PROVIDER_TOKEN: this container ships without the engine
    # package. test_nexgen_secret_shapes.py holds both to one corpus, so a provider added there and
    # forgotten here fails the build instead of showing up in a search snippet.
    re.compile(
        r"(?<![A-Za-z0-9])(?:"
        r"AKIA[0-9A-Z]{12,}"
        r"|gh[pousr]_[A-Za-z0-9]{20,}"
        r"|github_pat_[A-Za-z0-9_]{20,}"
        r"|sk-ant-[A-Za-z0-9_-]{20,}"
        r"|sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}"
        r"|sk-[A-Za-z0-9_-]{16,}"
        r"|AGE-SECRET-KEY-1[A-Z0-9]{20,}"
        r"|hf_[A-Za-z0-9]{30,}"
        r"|npm_[A-Za-z0-9]{36}"
        r"|AIza[0-9A-Za-z_-]{30,}"
        r"|(?:sk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"
        r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
        r")"
    ),
    re.compile(r"\b[A-Fa-f0-9]{40,}\b"),
    re.compile(r"\b[A-Za-z0-9+/_-]{43,}={0,2}\b"),
)


def _redact_snippet(text: str) -> str:
    for pattern in _REDACT_PATTERNS:
        text = pattern.sub(_REDACTED, text)
    return text


def _assemble_index(records: list[NoteRecord]) -> VaultIndex:
    """The lookup tables of a list of notes: the whole vault's, or one client's share of it."""
    records = sorted(records, key=lambda item: item.rel_path.lower())
    by_relative_lower = {record.rel_path.lower(): record for record in records}
    by_absolute_lower = {record.abs_path.as_posix().lower(): record for record in records}

    lookup: dict[str, list[NoteRecord]] = {}
    for record in records:
        keys = {
            _normalize_lookup(record.rel_path),
            _normalize_lookup(Path(record.rel_path).stem),
            _normalize_lookup(record.title),
        }
        for key in keys:
            if not key:
                continue
            lookup.setdefault(key, []).append(record)

    return VaultIndex(
        records=tuple(records),
        by_relative_lower=by_relative_lower,
        by_absolute_lower=by_absolute_lower,
        by_lookup={key: tuple(value) for key, value in lookup.items()},
    )


class VaultService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._policy = AccessPolicy(settings.vault_root, enforcing=settings.clients_file is not None)
        self._cached_index: VaultIndex | None = None
        self._cache_expires_at = 0.0
        # Views of the one index, per client reach: (index, spaces map, {read spaces: view}).
        self._views: tuple[VaultIndex, object, dict[frozenset[str], VaultIndex]] | None = None

    @property
    def root(self) -> Path:
        return self._settings.vault_root

    def space_names(self) -> frozenset[str]:
        """The spaces the vault's spaces file defines (plus `comune`): what a client may be granted."""
        return self._policy.space_map().names

    def read_filter(self):
        """The test of which paths this request's client may read, or None when it may read all."""
        return self._policy.read_filter()

    def get_start_here(self) -> dict[str, Any]:
        index = self._get_index()
        preferred_names = [
            self._settings.start_here_filename,
            "start-here.md",
            "README.md",
            "readme.md",
        ]

        for candidate in preferred_names:
            record = index.by_relative_lower.get(candidate.lower())
            if record:
                payload = self._note_payload(record)
                payload["related"] = self.list_related(record.rel_path, limit=5)["related"]
                return payload

        fallbacks = [
            record
            for record in index.records
            if "start" in _normalize_lookup(record.rel_path) or "readme" in record.rel_path.lower()
        ]
        if fallbacks:
            record = sorted(fallbacks, key=lambda item: item.rel_path.lower())[0]
            payload = self._note_payload(record)
            payload["related"] = self.list_related(record.rel_path, limit=5)["related"]
            return payload

        raise FileNotFoundError(
            f"No start note found. Expected {self._settings.start_here_filename} at the vault root; "
            "call search_notes with a word from its title to find the entry note."
        )

    def read_note(
        self,
        note_ref: str,
        max_chars: int | None = None,
        section: str | None = None,
    ) -> dict[str, Any]:
        """One note, or one section of it, within a character budget.

        `max_chars` bounds the text a single call returns; `section` reads one
        ATX-heading section with the hash `update_section` expects. Both are
        opt-in, so a small note answers exactly what it answered before.
        """
        record = self._resolve_note_ref(note_ref)
        if section is not None:
            return self._section_payload(record, section, _read_limit(max_chars))
        return self._note_payload(record, _read_limit(max_chars))

    def search_notes(self, query: str, limit: int | None = None) -> dict[str, Any]:
        cleaned_query = query.strip()
        if not cleaned_query:
            raise ValueError(
                "query cannot be empty: pass a word from the note's title, path, tag or body."
            )

        normalized_query = cleaned_query.lower()
        terms = [term for term in NON_WORD_RE.split(normalized_query) if term]
        search_limit = self._normalize_limit(limit)

        matches: list[tuple[int, NoteRecord]] = []
        for record in self._get_index().records:
            path_lower = record.rel_path.lower()
            title_lower = record.title.lower()
            body_lower = record.body.lower()

            score = 0
            if normalized_query in title_lower:
                score += 40
            if normalized_query in path_lower:
                score += 25
            if normalized_query in body_lower:
                score += 12

            for term in terms:
                if term in title_lower:
                    score += 12
                if term in path_lower:
                    score += 8
                if term in record.tags:
                    score += 8
                occurrences = body_lower.count(term)
                score += min(occurrences, 5) * 2

            if score > 0:
                matches.append((score, record))

        matches.sort(key=lambda item: (-item[0], item[1].rel_path.lower()))

        results = []
        for score, record in matches[:search_limit]:
            results.append(
                {
                    "path": record.rel_path,
                    "title": record.title,
                    "score": score,
                    "tags": list(record.tags),
                    "modified_at": record.modified_at,
                    "snippet": _make_snippet(record.body, cleaned_query, terms),
                }
            )

        return {
            "query": cleaned_query,
            "limit": search_limit,
            "matches": results,
            "total_matches": len(matches),
        }

    def list_related(self, note_ref: str, limit: int | None = None) -> dict[str, Any]:
        search_limit = self._normalize_limit(limit)
        record = self._resolve_note_ref(note_ref)
        index = self._get_index()

        related: list[dict[str, Any]] = []
        seen_paths: set[str] = {record.rel_path.lower()}

        for raw_link in record.raw_links:
            target = self._resolve_note_ref(raw_link, base_note=record, allow_missing=True)
            if not target:
                continue
            lowered = target.rel_path.lower()
            if lowered in seen_paths:
                continue
            seen_paths.add(lowered)
            related.append(
                {
                    "path": target.rel_path,
                    "title": target.title,
                    "relationship": "outgoing_link",
                    "reason": f"Referenced from {record.rel_path}",
                }
            )
            if len(related) >= search_limit:
                return {"note": record.rel_path, "related": related[:search_limit]}

        for candidate in index.records:
            if candidate.rel_path == record.rel_path:
                continue
            for raw_link in candidate.raw_links:
                target = self._resolve_note_ref(raw_link, base_note=candidate, allow_missing=True)
                if not target or target.rel_path != record.rel_path:
                    continue
                lowered = candidate.rel_path.lower()
                if lowered in seen_paths:
                    break
                seen_paths.add(lowered)
                related.append(
                    {
                        "path": candidate.rel_path,
                        "title": candidate.title,
                        "relationship": "backlink",
                        "reason": f"Links to {record.rel_path}",
                    }
                )
                break
            if len(related) >= search_limit:
                return {"note": record.rel_path, "related": related[:search_limit]}

        if record.tags:
            for candidate in index.records:
                if candidate.rel_path == record.rel_path:
                    continue
                lowered = candidate.rel_path.lower()
                if lowered in seen_paths:
                    continue
                shared_tags = sorted(set(record.tags).intersection(candidate.tags))
                if not shared_tags:
                    continue
                seen_paths.add(lowered)
                related.append(
                    {
                        "path": candidate.rel_path,
                        "title": candidate.title,
                        "relationship": "shared_tag",
                        "reason": f"Shared tags: {', '.join(shared_tags[:3])}",
                    }
                )
                if len(related) >= search_limit:
                    break

        return {"note": record.rel_path, "related": related[:search_limit]}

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

    def _map_resolve(self, target: str, base: NoteRecord | None, index: VaultIndex) -> tuple[str, str | None]:
        """Classify a link target: ("note", rel) | ("excluded", None) | ("broken", None).

        Same order as _resolve_note_ref, but total (never raises): an
        ambiguous stem still proves the target exists.
        """
        cleaned = target.replace("\\", "/").split("#", 1)[0].split("?", 1)[0].strip()
        if not cleaned:
            return "excluded", None
        record = self._resolve_path_like_ref(cleaned, index, base_note=base)
        if record:
            return "note", record.rel_path
        matches = sorted(index.by_lookup.get(_normalize_lookup(cleaned), ()), key=lambda r: r.rel_path)
        if matches:
            return "note", matches[0].rel_path
        candidates = [cleaned.lstrip("/")]
        if base is not None:
            candidates.append((Path(base.rel_path).parent / cleaned).as_posix())
        for candidate in candidates:
            probe = (self.root / candidate).resolve()
            try:
                probe.relative_to(self.root)
            except ValueError:
                continue
            if (probe.exists() or probe.with_suffix(".md").exists()) and not self._hidden_by_space(probe):
                return "excluded", None
        return "broken", None

    def _hidden_by_space(self, probe: Path) -> bool:
        """True when `probe` lies where this client may not read: it must then look like nothing is there.

        Without this a link to a note of another space would be told apart from a link to nothing
        (`excluded` against `broken`), which is how a caller could probe for names it may not see.
        A folder counts through a path inside it, because a space claims `folder/**`, not `folder`.
        """
        rel = probe.relative_to(self.root).as_posix()
        return not self._policy.can_read(f"{rel}/_" if probe.is_dir() else rel)

    def _moved_hint(self, target: str, index: VaultIndex) -> str | None:
        stem = _normalize_lookup(Path(target.replace("\\", "/")).stem)
        matches = sorted({record.rel_path for record in index.by_lookup.get(stem, ())})
        return matches[0] if len(matches) == 1 else None

    def _link_advisory(self, written_chunk: str, rel_path: str) -> list[dict[str, str]]:
        """Advisory-only: unresolved wikilink targets in the chunk that was
        JUST written. Never blocks anything — a forward link to a note the
        author will create next is a legitimate pattern."""

        index = self._get_index()
        base = index.by_relative_lower.get(rel_path.lower())
        unresolved: list[dict[str, str]] = []
        seen: set[str] = set()
        for target in _links_outside_fences(written_chunk):
            if target.lower() in seen:
                continue
            seen.add(target.lower())
            status, _ = self._map_resolve(target, base, index)
            if status != "broken":
                continue
            entry = {"target": target}
            hint = self._moved_hint(target, index)
            if hint:
                entry["hint"] = hint
            unresolved.append(entry)
        return unresolved

    def map_overview(self) -> dict[str, Any]:
        """Token-bounded structural overview: counts, top hubs, first broken
        links (with relocation hints) and first orphans."""

        index = self._get_index()
        inbound: Counter[str] = Counter()
        broken: list[dict[str, str]] = []
        archived_broken = 0
        outbound_count: dict[str, int] = {}
        total_links = 0
        for record in index.records:
            links = _links_outside_fences(record.body)
            outbound_count[record.rel_path] = len(links)
            total_links += len(links)
            generated = record.rel_path in MAP_GENERATED_SOURCES
            archived_source = "archive" in Path(record.rel_path).parts
            for target in links:
                status, resolved = self._map_resolve(target, record, index)
                if status == "note" and resolved and resolved != record.rel_path:
                    if not generated:
                        inbound[resolved] += 1
                elif status == "broken":
                    if archived_source:
                        archived_broken += 1
                        continue
                    entry = {"source": record.rel_path, "target": target}
                    hint = self._moved_hint(target, index)
                    if hint:
                        entry["hint"] = hint
                    broken.append(entry)

        orphans = sorted(
            record.rel_path
            for record in index.records
            if record.rel_path not in MAP_ORPHAN_EXEMPT
            and not record.rel_path.startswith(MAP_NON_NOTE_PREFIXES)
            and "archive" not in Path(record.rel_path).parts
            and outbound_count.get(record.rel_path, 0) == 0
            and inbound[record.rel_path] == 0
        )
        broken.sort(key=lambda entry: (entry["source"], entry["target"]))
        hubs = [
            {"path": rel, "inbound": count}
            for rel, count in sorted(inbound.items(), key=lambda item: (-item[1], item[0]))[:10]
        ]
        return {
            "notes": len(index.records),
            "links": total_links,
            "broken_count": len(broken),
            "archived_broken_count": archived_broken,
            "orphans_count": len(orphans),
            "broken": broken[:15],
            "broken_truncated": len(broken) > 15,
            "orphans": orphans[:15],
            "orphans_truncated": len(orphans) > 15,
            "hubs": hubs,
        }

    def recent_activity(self, limit: int | None = None) -> dict[str, Any]:
        search_limit = self._normalize_limit(limit)
        index = self._get_index()
        if self._settings.git_dir is not None:
            try:
                return self._recent_activity_git(index, search_limit)
            except Exception:
                pass
        return self._recent_activity_mtime(index, search_limit)

    def _recent_activity_git(self, index: VaultIndex, limit: int) -> dict[str, Any]:
        raw = self._run_git(
            [
                "-c",
                "core.quotePath=false",
                "log",
                f"--max-count={min(limit * 8, 300)}",
                "--name-only",
                "--pretty=format:\x01%H\x1f%cI\x1f%s",
            ],
            check=True,
        )
        commits: list[tuple[str, str, list[str]]] = []
        for line in raw.split("\n"):
            if line.startswith("\x01"):
                parts = line[1:].split("\x1f")
                commits.append((parts[1] if len(parts) > 1 else "", parts[2] if len(parts) > 2 else "", []))
            elif line.strip() and commits:
                commits[-1][2].append(line.strip())
        allowed = self._policy.read_filter()
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for commit_date, commit_message, paths in commits:
            # A commit message can name anything the commit touched: show it only when the client may
            # read every path of the commit, or it would carry the title of a note it cannot see.
            message_visible = allowed is None or all(allowed(path) for path in paths)
            for rel_path in paths:
                record = index.by_relative_lower.get(rel_path.lower())
                if record is None or rel_path in seen:
                    continue
                seen.add(rel_path)
                items.append(
                    {
                        "path": record.rel_path,
                        "title": record.title,
                        "modified_at": commit_date,
                        "message": commit_message if message_visible else "",
                    }
                )
                if len(items) >= limit:
                    return {"source": "git", "limit": limit, "items": items}
        return {"source": "git", "limit": limit, "items": items}

    def _recent_activity_mtime(self, index: VaultIndex, limit: int) -> dict[str, Any]:
        records = sorted(index.records, key=lambda item: item.modified_at, reverse=True)
        items = [
            {"path": record.rel_path, "title": record.title, "modified_at": record.modified_at}
            for record in records[:limit]
        ]
        return {"source": "mtime", "limit": limit, "items": items}

    def _get_index(self) -> VaultIndex:
        """The index as the caller of this request may see it: every tool reads through here.

        The one cached index holds every note the server may ever show. Each request narrows it to the
        notes its client may read, so a note of another space is absent from what any tool computes:
        not a hit, a title, a count, a link target or a suggestion.
        """
        base = self._get_base_index()
        allowed = self._policy.read_filter()
        if allowed is None:
            return base
        spaces = self._policy.space_map()
        reach = self._policy.client().read
        if self._views is None or self._views[0] is not base or self._views[1] is not spaces:
            self._views = (base, spaces, {})
        views = self._views[2]
        if reach not in views:
            views[reach] = _assemble_index([record for record in base.records if allowed(record.rel_path)])
        return views[reach]

    def _get_base_index(self) -> VaultIndex:
        now = time.monotonic()
        if self._cached_index and now < self._cache_expires_at:
            return self._cached_index

        records: list[NoteRecord] = []
        for current_root, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [
                name
                for name in dirnames
                if name not in self._settings.ignored_dirs and not name.startswith(".")
                and not Path(current_root, name).is_symlink()
            ]
            for filename in filenames:
                if filename.startswith("."):
                    continue
                path = Path(current_root, filename)
                if path.is_symlink():
                    # A symlink reads as its target: indexing it would serve
                    # outside-vault content (e.g. 99-SECRETS) under an
                    # allowed rel_path. Never index links.
                    continue
                if path.suffix.lower() not in NOTE_EXTENSIONS:
                    continue
                rel_path = path.relative_to(self.root).as_posix()
                if not self._path_allowed(rel_path):
                    continue

                text, truncated = _read_text(path, self._settings.max_note_bytes)
                stat = path.stat()
                body = _strip_frontmatter(text)[1]
                records.append(
                    NoteRecord(
                        abs_path=path.resolve(),
                        rel_path=rel_path,
                        title=_extract_title(text, path),
                        body=body,
                        full_content=text,
                        content_hash=_hash_text(text),
                        size_bytes=stat.st_size,
                        modified_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
                        truncated=truncated,
                        tags=_extract_tags(text),
                        raw_links=_extract_links(body),
                    )
                )

        index = _assemble_index(records)
        self._cached_index = index
        self._cache_expires_at = now + self._settings.cache_ttl_seconds
        return index

    def _path_allowed(self, rel_path: str) -> bool:
        include_prefixes = self._settings.include_path_prefixes
        if include_prefixes and not any(_prefix_matches(rel_path, prefix) for prefix in include_prefixes):
            return False

        exclude_prefixes = self._settings.exclude_path_prefixes
        if exclude_prefixes and any(_prefix_matches(rel_path, prefix) for prefix in exclude_prefixes):
            return False

        return True

    def _note_payload(self, record: NoteRecord, limit: int = DEFAULT_READ_CHARS) -> dict[str, Any]:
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

    def _section_payload(
        self, record: NoteRecord, section_heading: str, limit: int = DEFAULT_READ_CHARS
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

    def _normalize_limit(self, limit: int | None) -> int:
        if limit is None:
            return self._settings.default_search_limit
        return max(1, min(limit, self._settings.max_search_limit))

    def _resolve_note_ref(
        self,
        note_ref: str,
        *,
        base_note: NoteRecord | None = None,
        allow_missing: bool = False,
    ) -> NoteRecord | None:
        cleaned_ref = note_ref.strip()
        if not cleaned_ref:
            raise ValueError("note_ref cannot be empty")

        index = self._get_index()

        explicit_match = self._resolve_path_like_ref(cleaned_ref, index, base_note=base_note)
        if explicit_match:
            return explicit_match

        lookup_key = _normalize_lookup(cleaned_ref)
        candidates = list(index.by_lookup.get(lookup_key, ()))

        if not candidates:
            if allow_missing:
                return None
            closest = _closest_paths(index, cleaned_ref)
            hint = f"Closest matches: {', '.join(closest)}. " if closest else ""
            raise FileNotFoundError(
                f"No note matches '{note_ref}'. {hint}"
                "Call search_notes with a word from its title to get the exact path, then retry."
            )

        if len(candidates) > 1:
            candidate_paths = ", ".join(candidate.rel_path for candidate in candidates[:5])
            raise ValueError(
                f"Ambiguous note reference '{note_ref}': {candidate_paths}. "
                "Retry with the full relative path of the one you meant."
            )

        return candidates[0]

    def _resolve_path_like_ref(
        self,
        note_ref: str,
        index: VaultIndex,
        *,
        base_note: NoteRecord | None = None,
    ) -> NoteRecord | None:
        cleaned_ref = note_ref.replace("\\", "/").split("#", 1)[0].split("?", 1)[0].strip()
        if not cleaned_ref:
            return None

        candidate_paths: list[Path] = []
        if base_note:
            candidate_paths.append((self.root / Path(base_note.rel_path).parent / cleaned_ref).resolve())
        candidate_paths.append((self.root / cleaned_ref.lstrip("/")).resolve())

        for candidate_path in candidate_paths:
            try:
                candidate_path.relative_to(self.root)
            except ValueError:
                continue

            variants = [candidate_path]
            if candidate_path.suffix.lower() not in NOTE_EXTENSIONS:
                variants.extend(candidate_path.with_suffix(extension) for extension in sorted(NOTE_EXTENSIONS))

            for variant in variants:
                record = index.by_absolute_lower.get(variant.as_posix().lower())
                if record:
                    return record

        return None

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
                except OSError:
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
            except FileNotFoundError:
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

    @staticmethod
    def _is_orphan_temp(entry: str) -> bool:
        """An untracked `.<note>.<random>.tmp`: what `_write_note_file` leaves if the process dies
        between creating its temporary file and renaming it. It is never committed, so it showed up
        as an uncommitted change and every later write was refused until someone removed it by hand."""
        if not entry.startswith("?? "):
            return False
        name = entry[3:].rsplit("/", 1)[-1]
        return name.startswith(".") and name.endswith(".tmp")

    def _ensure_git_clean(self) -> None:
        # -z: NUL-separated and unquoted, so a path with spaces or accents is one entry.
        status = self._run_git_raw(["status", "--porcelain", "-z"])
        if status.returncode != 0:
            raise RuntimeError(status.stderr.strip() or "git status failed")
        entries = [entry for entry in status.stdout.split("\0") if entry]
        if any(not self._is_orphan_temp(entry) for entry in entries):
            raise RuntimeError(
                "Vault Git working tree has uncommitted changes. Nothing was written: wait for the "
                "other writer to commit, or ask the operator to commit the vault, then retry."
            )

    def _commit_note(self, rel_path: str, message: str, *, action: str) -> dict[str, Any]:
        safe_message = self._normalize_commit_message(message)
        self._run_git(["add", "--", rel_path], check=True)

        diff = self._run_git_raw(["diff", "--cached", "--quiet", "--", rel_path])
        if diff.returncode == 0:
            self._cached_index = None
            current_commit = self._run_git(["rev-parse", "HEAD"], check=True)
            current_text = (self.root / rel_path).read_text(encoding="utf-8")
            return {
                "path": rel_path,
                "action": action,
                "committed": False,
                "commit": current_commit,
                "content_hash": _hash_text(current_text),
                "message": safe_message,
            }
        if diff.returncode != 1:
            raise RuntimeError(diff.stderr.strip() or "git diff --cached failed")

        _, trailers = self._policy.commit_identity(self._settings.git_author_name)
        self._run_git(["commit", "-m", safe_message, "-m", trailers, "--", rel_path], check=True)
        commit = self._run_git(["rev-parse", "HEAD"], check=True)
        current_text = (self.root / rel_path).read_text(encoding="utf-8")
        self._cached_index = None
        return {
            "path": rel_path,
            "action": action,
            "committed": True,
            "commit": commit,
            "content_hash": _hash_text(current_text),
            "message": safe_message,
        }

    def _normalize_commit_message(self, message: str) -> str:
        cleaned = " ".join(message.strip().split())
        if not cleaned:
            cleaned = "vault: update note"
        return cleaned[:200]

    def _run_git(self, args: list[str], *, check: bool) -> str:
        result = self._run_git_raw(args)
        if check and result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
        return result.stdout.strip()

    def _run_git_raw(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        if self._settings.git_dir is None:
            raise RuntimeError("VAULT_GIT_DIR is not configured")

        env = os.environ.copy()
        env["HOME"] = env.get("HOME") or "/tmp"
        author, _ = self._policy.commit_identity(self._settings.git_author_name)
        env["GIT_AUTHOR_NAME"] = author
        env["GIT_AUTHOR_EMAIL"] = self._settings.git_author_email
        env["GIT_COMMITTER_NAME"] = author
        env["GIT_COMMITTER_EMAIL"] = self._settings.git_author_email

        command = [
            "git",
            f"--work-tree={self.root}",
            f"--git-dir={self._settings.git_dir}",
            *args,
        ]
        return subprocess.run(
            command,
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            env=env,
            timeout=30,
        )
