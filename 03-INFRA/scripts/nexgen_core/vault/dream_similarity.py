"""Find, in the whole text of every eligible note, the sentences that talk about the same thing.

One job: cut notes into sentences and rank them against a bot fact by shared word stems, so the
model (in the prompt) and the model-free refusal (dream_known) both look at the entire note and
never at its opening lines only.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nexgen_core.vault.dream_sources import MemoryItem, NoteItem

WORD = re.compile(r"[^\W\d_]{2,}|\d+")
STOP_WORDS = set("""
    ad al alla alle allo agli anche ancora avere abbiamo ha che chi ci come con da dal dalla dai dei del dell della
    delle di dove è ed era fra gli gia già hanno il in la le lo ma mia nei nel nell nella non ogni per più poi quale
    quel questa questo se senza si sia sono sta stato stata stati su sul sulla tra un una uno va viene vanno
    all an and are as at be been both but by can could did do does each for from had has have how if in into is it may
    me more most must no not of on one only or our out should so some than that the their them then there these they
    this those through to too up us use used very was we were what when where which who will with would you your
""".split())
STEM_CHARS = 5
SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
HEADING = re.compile(r"^\s*#+\s+(.*)$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)]|\|)\s*")
MAX_MATCHES = 3
MAX_PASSAGE = 900
MAX_LINE = 400
MIN_QUERY_COVERAGE = 0.25


@dataclass(frozen=True)
class SimilarNote:
    """A note reference and the evidence shown under one candidate in the prompt."""

    ref: str
    rel: str
    title: str
    passage: str


@dataclass(frozen=True)
class Sentence:
    """One sentence of a note; `context` holds the stems of its title and heading."""

    rel: str
    title: str
    text: str
    stems: frozenset[str]
    context: frozenset[str]


def stems(text: str) -> set[str]:
    """Meaningful words cut to a common prefix, so that inflected forms meet; numbers stay whole."""
    return {word[:STEM_CHARS] for word in WORD.findall(text.casefold())
            if word not in STOP_WORDS}


def _blocks(body: str) -> list[tuple[bool, str]]:
    """Headings, list rows and paragraphs; a sentence wrapped over several lines stays whole."""
    blocks: list[tuple[bool, str]] = []
    open_block = False
    for line in body.splitlines():
        heading = HEADING.match(line)
        text = line.strip()
        if heading or not text:
            if heading:
                blocks.append((True, heading.group(1)))
            open_block = False
        elif open_block and not ITEM.match(line):
            blocks[-1] = (False, f"{blocks[-1][1]} {text}")
        else:
            blocks.append((False, text))
            open_block = True
    return blocks


def sentences(note: NoteItem) -> list[Sentence]:
    """Every sentence of the whole note body, each carrying its heading."""
    found = []
    title = stems(note.title)
    context = frozenset(title)
    for is_heading, block in _blocks(note.body):
        if is_heading:
            context = frozenset(title | stems(block))
            continue
        for part in SENTENCE_END.split(block):
            words = stems(part)
            if words:
                found.append(Sentence(note.rel, note.title, part, frozenset(words), context))
    return found


def _passage(ranked: list[tuple[float, int, Sentence]]) -> str:
    """The best sentences up to a strict cap, printed in their reading order."""
    chosen = {}
    left = MAX_PASSAGE
    for _, position, sentence in sorted(ranked, key=lambda item: (-item[0], item[1])):
        chosen[position] = sentence.text[:min(left, MAX_LINE)]
        left -= len(chosen[position]) + 1
        if left <= 0:
            break
    return "\n".join(chosen[position] for position in sorted(chosen))


def find_related(rows: list[MemoryItem], notes: list[NoteItem]) -> dict[str, list[SimilarNote]]:
    """Rank notes by their best sentence, weighting rare words, and keep the matching sentences."""
    if not rows or not notes:
        return {}
    indexed = [(note, sentences(note)) for note in notes]
    counts: Counter[str] = Counter()
    for _, found in indexed:
        counts.update(set().union(*(sentence.stems | sentence.context for sentence in found)))
    weights = {word: 1 + math.log((len(notes) + 1) / (count + 1)) for word, count in counts.items()}
    unseen = 1 + math.log(len(notes) + 1)
    match_id = 0
    related = {}
    for row in rows:
        query = stems(f"{row.text}\n{row.body}")
        threshold = sum(weights.get(word, unseen) for word in sorted(query)) * MIN_QUERY_COVERAGE
        matches = []
        for note, found in indexed:
            ranked, matched = [], set()
            for position, sentence in enumerate(found):
                if not query & sentence.stems:
                    continue
                shared = query & (sentence.stems | sentence.context)
                matched |= shared
                ranked.append((sum(weights[word] for word in sorted(shared)), position, sentence))
            score = max((item[0] for item in ranked), default=0)
            if len(matched) >= 2 and score >= threshold:
                matches.append((score, note, ranked))
        for _, note, ranked in sorted(matches, key=lambda match: (-match[0], match[1].rel))[:MAX_MATCHES]:
            match_id += 1
            related.setdefault(row.ref, []).append(
                SimilarNote(f"s{match_id}", note.rel, note.title, _passage(ranked)))
    return related
