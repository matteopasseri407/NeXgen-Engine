"""Say, without a model, whether the Vault already states a fact or states a different value for it.

One job: compare one proposed fact with every sentence of every eligible note. Same subject and
same dates and numbers means it is already there; same subject with another date or number means
two sources disagree. It is a second net under the model: a paraphrase that shares no words with
the note still passes, and the person reads the proposal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from nexgen_core.vault.dream_similarity import Sentence, stems

MONTHS = {name: number for number, names in enumerate((
    "gennaio january", "febbraio february", "marzo march", "aprile april", "maggio may", "giugno june",
    "luglio july", "agosto august", "settembre september", "ottobre october", "novembre november",
    "dicembre december"), start=1) for name in names.split()}
_MONTH = "|".join(MONTHS)
DATE = re.compile(
    rf"\b(?:(?P<iy>\d{{4}})-(?P<im>\d{{1,2}})-(?P<id>\d{{1,2}})"
    rf"|(?P<sd>\d{{1,2}})/(?P<sm>\d{{1,2}})(?:/(?P<sy>\d{{4}}))?"
    rf"|(?P<wd>\d{{1,2}})[°º]?\s+(?P<wm>{_MONTH})(?:\s+(?P<wy>\d{{4}}))?"
    rf"|(?P<em>{_MONTH})\s+(?P<ed>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<ey>\d{{4}}))?)\b", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
#: The day a row or an appended line was written is not part of the fact it states.
STAMP = re.compile(r"^\s*(?:-\s+)?\d{4}-\d{2}-\d{2}(?:\s*\([^)]*\))?\s*:\s*")
NEGATION = re.compile(r"\b(?:non|not|never|mai|no)\b", re.IGNORECASE)
MIN_VALUED_COVERAGE = 0.7
MIN_PLAIN_COVERAGE = 0.8
MIN_PLAIN_WORDS = 4


@dataclass(frozen=True)
class Verdict:
    """Why a fact is not new: `conflict` is true when the recorded sentence gives another value."""

    conflict: bool
    sentence: Sentence


def _values(text: str) -> tuple[set[tuple[int, int, int]], set[str]]:
    """Dates as (year or 0, month, day), and every number that is not part of a date."""
    text = STAMP.sub("", text)
    dates = set()
    for found in DATE.finditer(text):
        part = found.groupdict()
        month = part["im"] or part["sm"] or MONTHS[(part["wm"] or part["em"]).lower()]
        year = part["iy"] or part["sy"] or part["wy"] or part["ey"] or 0
        dates.add((int(year), int(month), int(part["id"] or part["sd"] or part["wd"] or part["ed"])))
    return dates, {number.replace(",", ".") for number in NUMBER.findall(DATE.sub(" ", text))}


def _same_day(one: tuple[int, int, int], other: tuple[int, int, int]) -> bool:
    """A missing year matches any year."""
    return one[1:] == other[1:] and (not one[0] or not other[0] or one[0] == other[0])


def _subject(text: str) -> set[str]:
    """The words of a statement, without its values and month names."""
    plain = NUMBER.sub(" ", DATE.sub(" ", STAMP.sub("", text)))
    return stems(plain) - {name[:5] for name in MONTHS}


def judge(fact: str, sentences: list[Sentence]) -> Verdict | None:
    """The sentence that already says this, or the one that disagrees; None when the fact is new."""
    words = _subject(fact)
    dates, numbers = _values(fact)
    valued = bool(dates or numbers)
    disagreement = None
    for sentence in sentences:
        # cheap set test first: a whole Vault is tens of thousands of sentences
        if not words & sentence.stems or len(words & (sentence.stems | sentence.context)) < MIN_VALUED_COVERAGE * len(words):
            continue
        said = _subject(sentence.text)
        shared = words & (said | sentence.context)
        if not words & said or bool(NEGATION.search(fact)) != bool(NEGATION.search(sentence.text)):
            continue
        if len(shared) / len(words) < (MIN_VALUED_COVERAGE if valued else MIN_PLAIN_COVERAGE):
            continue
        other_dates, other_numbers = _values(sentence.text)
        missing_dates = {date for date in dates if not any(_same_day(date, other) for other in other_dates)}
        missing_numbers = numbers - other_numbers
        if not missing_dates and not missing_numbers:
            # one word alone says nothing: it takes a value beside it, or a whole plain statement
            if len(shared) + len(dates) + len(numbers) >= 2 if valued else len(words) >= MIN_PLAIN_WORDS:
                return Verdict(False, sentence)
        elif len(shared) < 2:
            continue
        elif (missing_dates and other_dates) or (missing_numbers and other_numbers - numbers):
            disagreement = disagreement or Verdict(True, sentence)
    return disagreement


def closest(fact: str, sentences: list[Sentence]) -> Sentence | None:
    """The sentence sharing most words with the fact, to quote against a conflict the model reported."""
    words = _subject(fact)
    best = max(sentences, key=lambda sentence: len(words & sentence.stems), default=None)
    return best if best and words & best.stems else None
