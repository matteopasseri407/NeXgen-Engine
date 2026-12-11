"""The words Dreaming sends to a tool-less model, and nothing else.

One job: render the collected rows and notes, the broken links and the four
operations into one prompt that asks for a JSON array. No model call, no file
read, no decision: a caller hands over what the scan found and gets the text.
"""
from __future__ import annotations

from nexgen_core.i18n import detect_language
from nexgen_core.vault.dream_config import DreamConfig, row_removal_limit
from nexgen_core.vault.dream_sources import Collected

ROW_CHARS = 240
NOTE_CHARS = 600
BROKEN_LIMIT = 20


def _cut(text: str, limit: int) -> str:
    """One line, at most `limit` characters, without a trailing space."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _rows_section(collected: Collected) -> list[str]:
    """The bot-memory rows, one reference each."""
    lines = ["## Bot memory rows (new or changed since the last pass)"]
    if not collected.rows:
        return lines + ["(none)", ""]
    for item in collected.rows:
        where = f"{item.bot}/{item.path.name}" if item.path else item.bot
        corroboration = f"; corroborated by {item.shared_bots} bots" if item.shared_bots >= 2 else ""
        lines.append(f"- {item.ref} ({where}{corroboration}): {_cut(item.text, ROW_CHARS)}")
        if item.kind == "note" and item.body:
            lines.append(f"  body: {_cut(item.body, NOTE_CHARS)}")
    return lines + [""]


def _notes_section(collected: Collected) -> list[str]:
    """The Vault notes, one reference each."""
    lines = ["## Vault notes (changed or due for periodic review)"]
    if not collected.notes:
        return lines + ["(none)", ""]
    for note in collected.notes:
        body = note.text.split("---", 2)[-1] if note.text.startswith("---") else note.text
        lines += [f"- {note.ref} ({note.rel}) title: {note.title}", f"  {_cut(body, NOTE_CHARS)}"]
    return lines + [""]


def _broken_section(collected: Collected) -> list[str]:
    """The dead wikilinks in the collected notes, with vault-map's move hint when it has one."""
    lines = ["## Broken wikilinks in those notes"]
    if not collected.broken:
        return lines + ["(none)", ""]
    for entry in collected.broken[:BROKEN_LIMIT]:
        hint = f" (a note with that name is now at {entry['hint']})" if entry.get("hint") else ""
        lines.append(f"- {entry['source']}: [[{entry['target']}]]{hint}")
    return lines + [""]


def build_prompt(collected: Collected, config: DreamConfig) -> str:
    """The whole prompt: role, rules, data, operations, one output shape."""
    row_budget = row_removal_limit(collected.all_row_count)
    sections = [
        "You review shared Vault knowledge for Dreaming. You have no tools and no filesystem access.",
        "You are given numbered bot-memory rows (m1, m2, ...) and numbered Vault notes (v1, v2, ...).",
        "Answer with ONE JSON array and nothing else: no prose, no code fence, no explanation.",
        "",
        "## Rules",
        "- Use only references that appear below. Never invent a ref or a fact.",
        f"- Write each operation's short 'why' for a human reader, in language '{detect_language()}'.",
        "- Corroboration by independent bots is strong evidence that a fact is useful in the shared Vault.",
        "- Keep rules about how a bot works in its memory. Promote facts useful to everyone, such as project status, decisions or technical facts.",
        "- Never merge unrelated notes, never archive a note you did not read, and when in doubt do nothing.",
        "- Archive or merge, never delete. Every change is one git commit the person can revert.",
        "- Use at most one operation per ref. Do not repeat a ref.",
        f"- At most {config.max_operations} operations, and at most {row_budget} rows may leave bot memory this pass.",
        "- Sensitive material was already removed before this prompt: do not look for it, do not mention it.",
        "",
        "## Operations (use these exact names)",
        '1. "promuovi": a bot row is durable shared knowledge. Fields: ref (m...), title, why, tags (list, optional), text (optional rewritten body).',
        '2. "unisci": one Vault note says the same thing as another. Fields: source (v...), target (v...), why. The target receives the source text and the source is archived.',
        '3. "archivia": a Vault note is finished, stale or superseded. Fields: ref (v...), why.',
        '4. "collega": a wikilink points nowhere and the real note is known. Fields: ref (v...), old ("[[exact text]]"), new ("[[existing note]]"), why.',
        "",
        "Example:",
        '[{"op": "promuovi", "ref": "m1", "title": "The decision", "why": "It affects both teams", "tags": ["decision"]},',
        ' {"op": "collega", "ref": "v2", "old": "[[old note]]", "new": "[[01-NOTES/real note]]", "why": "the note moved"}]',
        "",
        *_rows_section(collected),
        *_notes_section(collected),
        *_broken_section(collected),
        "## Output",
        "One JSON array of operations. An empty array [] is a valid answer.",
    ]
    return "\n".join(sections) + "\n"
