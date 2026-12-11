"""Find Dreaming operations that can be justified without a model."""
from __future__ import annotations

from dataclasses import replace

from nexgen_core.i18n import t
from nexgen_core.tools.vault_map import WIKILINK_RE
from nexgen_core.vault.dream_sources import Collected


def entries(collected: Collected) -> list[dict]:
    """Offer one exact link repair per source."""
    light = []
    notes = {note.rel: note for note in collected.notes}
    fixed: set[str] = set()
    for link in collected.broken:
        note = notes[link["source"]]
        hint = link.get("hint")
        if not hint or note.ref in fixed or any(char in hint for char in "[]|#"):
            continue
        for match in WIKILINK_RE.finditer(note.text):
            content = match.group(1)
            target = content.split("|", 1)[0].split("#", 1)[0]
            if target.strip() != link["target"]:
                continue
            suffix = content[len(target):]
            light.append({"op": "collega", "ref": note.ref, "old": match.group(), "new": f"[[{hint}{suffix}]]",
                          "why": t("Only one note matches the missing destination.")})
            fixed.add(note.ref)
            break

    return light


def remaining(collected: Collected, operations) -> Collected:
    """Omit notes whose links have already been handled from the general review."""
    handled = {ref for op in operations if op.status == "valid" for ref in op.refs}
    notes = [note for note in collected.notes if note.ref not in handled]
    sources = {note.rel for note in notes}
    return replace(collected, notes=notes,
                   broken=[link for link in collected.broken if link["source"] in sources])
