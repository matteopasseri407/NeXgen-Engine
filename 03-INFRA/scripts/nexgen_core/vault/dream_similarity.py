"""Find relevant passages in the eligible notes Dreaming already has in memory."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nexgen_core.vault.dream_sources import MemoryItem, NoteItem

WORD = re.compile(r"[^\W\d_]{2,}")
STOP_WORDS = set("""
    al alla allo anche avere che chi come con da dal dai dei del della delle di dove è ed fra gli hanno il in
    la le lo ma mia nei nel nella non per più poi quale quel questa questo se senza si sia sono stato su sulla tra un una uno
    all an and are as at be been both but by can could did do does each for from had has have how if in into is it may
    me more most must no not of on one only or our out should so some than that the their them then there these they
    this those through to too up us use used very was we were what when where which who will with would you your
""".split())
MAX_MATCHES = 3
MAX_PASSAGE = 400
MIN_QUERY_COVERAGE = 0.30


@dataclass(frozen=True)
class SimilarNote:
    """A note reference and the evidence shown under one candidate in the prompt."""

    ref: str
    rel: str
    title: str
    passage: str


def _words(text: str) -> set[str]:
    """Keep distinct Unicode words that contribute meaning."""
    return set(WORD.findall(text.casefold())) - STOP_WORDS


def _passage(lines: list[tuple[str, set[str]]], shared: set[str], weights: dict[str, float]) -> str:
    """Choose matching lines by weight, preserving their reading order and keeping a strict cap."""
    ranked = sorted((i for i, (_, words) in enumerate(lines) if words & shared),
                    key=lambda i: -sum(weights[word] for word in sorted(lines[i][1] & shared)))
    snippets = {}
    left = MAX_PASSAGE
    for i in ranked:
        line = lines[i][0]
        if len(line) > left:
            hit = next((match.start() for match in WORD.finditer(line) if match.group().casefold() in shared), 0)
            line = line[max(0, hit - left // 4):]
        snippets[i] = line[:left]
        left -= len(snippets[i]) + 1
        if left <= 0:
            break
    return "\n".join(snippets[i] for i in sorted(snippets))


def find_related(rows: list[MemoryItem], notes: list[NoteItem]) -> dict[str, list[SimilarNote]]:
    """Rank overlapping terms by inverse document frequency and keep excerpts for the best notes."""
    if not rows or not notes:
        return {}
    indexed = []
    counts: Counter[str] = Counter()
    for note in notes:
        lines = [(line.strip(), _words(line)) for line in note.body.splitlines() if line.strip()]
        terms = set().union(*(words for _, words in lines))
        counts.update(terms)
        indexed.append((note, lines, terms))
    weights = {word: 1 + math.log((len(notes) + 1) / (count + 1)) for word, count in counts.items()}
    match_id = 0
    related = {}
    for row in rows:
        query = _words(f"{row.text}\n{row.body}")
        max_score = sum(weights.get(word, 1 + math.log(len(notes) + 1)) for word in sorted(query))
        matches = []
        for note, lines, terms in indexed:
            shared = query & terms
            score = sum(weights[word] for word in sorted(shared))
            if len(shared) >= 2 and score >= max_score * MIN_QUERY_COVERAGE:
                matches.append((score, note, lines, shared))
        for _, note, lines, shared in sorted(matches, key=lambda match: (-match[0], match[1].rel))[:MAX_MATCHES]:
            match_id += 1
            related.setdefault(row.ref, []).append(
                SimilarNote(f"s{match_id}", note.rel, note.title, _passage(lines, shared, weights)))
    return related
