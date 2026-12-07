from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .vault import NoteRecord, VaultIndex


def _add_related_tags(
    record: NoteRecord, index: VaultIndex, seen_paths: set[str],
    related: list[dict[str, Any]], search_limit: int,
) -> None:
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
