"""Persist reviewed input hashes and the review rotation for the next Dreaming pass."""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from nexgen_core.files import write_private_text
from nexgen_core.vault.dream_sources import Collected, DreamState


STATE_FILE = "state.json"


def load_state(path: Path) -> DreamState:
    """Read the previous snapshot, or start with an empty state."""
    if not path.is_file():
        return DreamState()
    data = json.loads(path.read_text(encoding="utf-8"))
    return DreamState(**data)


def save_state(path: Path, state: DreamState) -> None:
    """Atomically store hashes only, with the time when each note was reviewed."""
    write_private_text(path, json.dumps(asdict(state), indent=2, sort_keys=True) + "\n")


def next_state(previous: DreamState, collected: Collected, stamp: str) -> DreamState:
    """Remember reviewed inputs only, so items beyond the limits can be offered again."""
    current_notes = set(collected.note_snapshot)
    notes = {key: value for key, value in previous.notes.items() if key in current_notes}
    notes.update({item.rel: item.digest for item in collected.notes})
    shown = {key: value for key, value in previous.shown.items() if key in current_notes}
    shown.update({item.rel: stamp for item in collected.notes})
    reported: dict[str, list[str]] = defaultdict(list)
    for item in collected.rows:
        for key, _bot in item.copies:
            reported[key].append(item.digest)
    rows = {}
    for key, hashes in collected.row_snapshot.items():
        present = set(hashes)
        old = [value for value in previous.rows.get(key, []) if value in present]
        rows[key] = list(dict.fromkeys(old + reported[key]))
    memory_files = {key: value for key, value in previous.memory_files.items() if key in collected.memory_snapshot}
    memory_files.update({item.key: item.digest for item in collected.rows if item.kind == "note"})
    return DreamState(last_run=stamp, notes=notes, rows=rows, memory_files=memory_files, shown=shown)
