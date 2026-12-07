"""The vault service: the facade the server and the tests import.

Each responsibility has a module of its own (note_text, snippets, note_payloads,
vault_index, vault_links, vault_git, vault_writes); `VaultService` composes them and
keeps the read tools, the activity feed and the constructor. Every name that used to
live here is re-exported, so `from vault_mcp_server.vault import ...` is unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .access import AccessPolicy
from .config import Settings
from .note_payloads import note_payload, section_payload
from .note_text import (  # noqa: F401  (re-exported: vault.py stays the import point)
    DEFAULT_READ_CHARS,
    NON_WORD_RE,
    NOTE_EXTENSIONS,
    NoteRecord,
    NoteSection,
    VaultIndex,
    _cut_text,
    _extract_links,
    _extract_tags,
    _extract_title,
    _hash_text,
    _links_outside_fences,
    _match_section,
    _normalize_lookup,
    _normalize_prefix,
    _parse_sections,
    _prefix_matches,
    _read_limit,
    _read_text,
    _strip_frontmatter,
)
from .snippets import SNIPPET_SIZE, _make_snippet, _redact_snippet  # noqa: F401
from .vault_git import GitMixin
from .vault_index import IndexMixin, _assemble_index, _closest_paths  # noqa: F401
from .vault_links import (  # noqa: F401
    MAP_GENERATED_SOURCES,
    MAP_NON_NOTE_PREFIXES,
    MAP_ORPHAN_EXEMPT,
    LinksMixin,
)
from .vault_writes import WritesMixin


class VaultService(IndexMixin, LinksMixin, GitMixin, WritesMixin):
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
                payload = note_payload(record)
                payload["related"] = self.list_related(record.rel_path, limit=5)["related"]
                return payload

        fallbacks = [
            record
            for record in index.records
            if "start" in _normalize_lookup(record.rel_path) or "readme" in record.rel_path.lower()
        ]
        if fallbacks:
            record = sorted(fallbacks, key=lambda item: item.rel_path.lower())[0]
            payload = note_payload(record)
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
            return section_payload(record, section, _read_limit(max_chars))
        return note_payload(record, _read_limit(max_chars))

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
