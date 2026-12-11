"""Find Dreaming operations that can be justified without a model."""
from __future__ import annotations

from dataclasses import replace

from nexgen_core.i18n import t
from nexgen_core.tools.vault_map import WIKILINK_RE
from nexgen_core.vault.dream_sources import Collected


def entries(collected: Collected) -> list[dict]:
    """Offer one exact repair per source, and one promotion per identical cross-bot fact."""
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

    facts: set[str] = set()
    for item in collected.rows:
        if len(item.identical_bots) < 2 or item.text in facts:
            continue
        light.append({"op": "promuovi", "ref": item.ref, "_identical": True,
                      "why": t("The same fact is saved by {count} bots.", count=len(item.identical_bots))})
        facts.add(item.text)
    return light


def remaining(collected: Collected, operations) -> Collected:
    """Leave deterministic operations and exact copies of their facts out of the model input."""
    valid = [op for op in operations if op.status == "valid"]
    handled = {ref for op in valid for ref in op.refs}
    facts = {op.payload["row_text"] for op in valid if op.kind == "promuovi"}
    notes = [note for note in collected.notes if note.ref not in handled]
    sources = {note.rel for note in notes}
    return replace(collected, notes=notes,
                   rows=[row for row in collected.rows if row.ref not in handled and row.text not in facts],
                   broken=[link for link in collected.broken if link["source"] in sources])
