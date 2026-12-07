"""Links and the structural map: related notes, link resolution, broken links, orphans, hubs.

Every note this reads comes from `_get_index`, the client's own view, and
`_hidden_by_space` makes a link to a hidden note look like a link to nothing.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .note_text import NoteRecord, VaultIndex, _links_outside_fences, _normalize_lookup
from .related import _add_related_tags

# Structural-map semantics, kept deliberately identical to vault-map.py:
# generated indexes link everything (never rescue orphans, never inflate
# hubs), infrastructure/export markdown is not a knowledge note, archived
# notes are deliberately parked, and fenced code is quotation.
MAP_NON_NOTE_PREFIXES = ("01-ME/cv-artifacts/", "03-INFRA/agent-universal-layer/")


MAP_GENERATED_SOURCES = {"99-INDEX/note-index.md"}


MAP_ORPHAN_EXEMPT = {"00-START-HERE.md"} | MAP_GENERATED_SOURCES


class LinksMixin:
    """Related notes, link classification and the map overview of `VaultService`."""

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

        _add_related_tags(record, index, seen_paths, related, search_limit)

        return {"note": record.rel_path, "related": related[:search_limit]}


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
            except ValueError:  # nexgen: allow reason="a probe outside the vault root proves nothing about this vault: try the next candidate"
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
