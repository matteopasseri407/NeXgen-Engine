"""The planning half of a bump: which verdicts may move, and the surgical edit of one pin.

One job: pure functions over verdicts and manifest text, with no file and no network. `thirdparty_bump`
re-exports every name here, so the beat, the update command and the tests keep importing them from where
they always did.
"""
from __future__ import annotations

from nexgen_core.manifest_text import entry_span as _entry_span

def collect_plan(payload: dict) -> tuple[list[dict], list[dict]]:
    """Splits verdicts into raisable pins and held ones.

    A raisable item needs a precise target; a verdict without one stays
    held no matter what the judge said. Tiers stay separate: the hourly
    beat moves AUTO on its own, a human says one yes for BATCH.
    """
    auto, batch, held = [], [], []
    for tier, bucket in (("auto", auto), ("batch", batch)):
        items = payload.get(tier)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            (bucket if isinstance(item.get("target"), dict) else held).append(item)
    hold_items = payload.get("hold")
    if isinstance(hold_items, list):
        for item in hold_items:
            if isinstance(item, dict):
                held.append(item)
    return auto, batch, held


def _target_of(item: object) -> dict:
    """The bump target of a verdict item, or {} when malformed.

    A non-dict target (or a non-dict item) never crashes the command:
    without a precise target the item is simply not raisable.
    """
    if not isinstance(item, dict):
        return {}
    target = item.get("target")
    return target if isinstance(target, dict) else {}


def _replace_in_entries(text: str, carriers: list[tuple[str, str | None]],
                        old: str, new: str) -> tuple[str, int]:
    """Rewrites old to new on exactly the approved carriers' pin lines.

    Git pins match only their own field line (`commit:` or `rev:`), so a
    held field with the same SHA in the same entry stays put. Npm tokens
    rewrite inside the entry block, where install token and deps spec
    name the same package upgrade.
    """
    import re

    def _field_pattern(field: str | None) -> re.Pattern[str] | None:
        if field == "commit":
            return re.compile(rf"^(\s*commit:\s*[\"']?){re.escape(old)}([\"']?\s*(?:#.*)?)$",
                              re.MULTILINE)
        if field == "deps.rev":
            return re.compile(rf"^(\s*rev:\s*[\"']?){re.escape(old)}([\"']?\s*(?:#.*)?)$",
                              re.MULTILINE)
        return None

    replaced = 0
    for name, field in carriers:
        span = _entry_span(text, name)
        if span is None:
            continue
        start, end = span
        block = text[start:end]
        pattern = _field_pattern(field)
        if pattern is None:
            # Token-boundary replace: approving pkg@1.0.0 must never
            # rewrite otherpkg@1.0.0 in the same entry.
            token_pat = re.compile(rf"(?<![\w@./-]){re.escape(old)}(?![\w@./+-])")
            block, count = token_pat.subn(new, block)
            if not count:
                continue
        else:
            block, count = pattern.subn(rf"\g<1>{new}\g<2>", block)
            if not count:
                continue
        replaced += 1
        text = text[:start] + block + text[end:]
    return text, replaced
