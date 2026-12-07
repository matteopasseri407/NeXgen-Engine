"""The vault index: the one cached scan of the notes and the view each client gets of it.

`_get_index` is where every tool reads: it narrows the single cache to what the
request's client may read. The lookup of a note reference lives here too, so a
reference that names a hidden note fails exactly like one that names nothing.
"""

from __future__ import annotations

import difflib
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from .note_text import (
    NOTE_EXTENSIONS,
    NoteRecord,
    VaultIndex,
    _extract_links,
    _extract_tags,
    _extract_title,
    _hash_text,
    _normalize_lookup,
    _prefix_matches,
    _read_text,
    _strip_frontmatter,
)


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


class IndexMixin:
    """Index, cache and note-reference lookup of `VaultService`."""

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
            except ValueError:  # nexgen: allow reason="a candidate outside the vault root is not a note of this vault: try the next one"
                continue

            variants = [candidate_path]
            if candidate_path.suffix.lower() not in NOTE_EXTENSIONS:
                variants.extend(candidate_path.with_suffix(extension) for extension in sorted(NOTE_EXTENSIONS))

            for variant in variants:
                record = index.by_absolute_lower.get(variant.as_posix().lower())
                if record:
                    return record

        return None
