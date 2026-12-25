"""The doctor's plain report: a verdict on the first line, then each problem once, worst first.

One job: turn a `Report` into the page a person reads. The outcomes stay as they are (the verbose report and the
JSON list every one of them); this view only folds the ones that say the same thing into a single entry with its
count and its first three check names, and puts what is broken before what could not be verified and before the
notices. Each entry gives what happened, why when the check knows, and the command that fixes it.
"""
from __future__ import annotations

from nexgen_core.i18n import t

#: How many check names a folded entry shows before it says "and more".
SHOWN_NAMES = 3


def _fold(outcomes) -> list[tuple[object, list[str]]]:
    """Outcomes with the same message become one entry: the first of them and the ids of all."""
    entries: dict[str, tuple[object, list[str]]] = {}
    for outcome in outcomes:
        entries.setdefault(outcome.message, (outcome, []))[1].append(outcome.id)
    return list(entries.values())


def _counts(ids: list[str]) -> str:
    """` (5 times: a, b, c and more)` for a folded entry, nothing for a single one."""
    if len(ids) < 2:
        return ""
    names = ", ".join(dict.fromkeys(ids[:SHOWN_NAMES]))
    more = t(" and more") if len(ids) > SHOWN_NAMES and len(set(ids)) > SHOWN_NAMES else ""
    if len(set(ids)) == 1:
        return " " + t("({count} times)", count=len(ids))
    return " " + t("({count} times: {names}{more})", count=len(ids), names=names, more=more)


def _entry(number: int | None, outcome, ids: list[str]) -> list[str]:
    lead = f"{number}. " if number else "- "
    pad = " " * len(lead)
    lines = [f"  {lead}{outcome.message}{_counts(ids)}"]
    if outcome.why:
        lines.append(f"  {pad}{t('Why:')} {outcome.why}")
    if outcome.action:
        lines.append(f"  {pad}{t('Fix:')} {outcome.action}")
    return lines


def _verdict(fix: int, notices: int, passed: int) -> str:
    if not fix and not notices:
        return t("Everything is aligned and working ({count} checks passed).", count=passed)
    notice_text = t("{count} notice", count=notices) if notices == 1 else t("{count} notices", count=notices)
    if not fix:
        return t("Nothing to fix, {notices}.", notices=notice_text)
    fix_text = t("{count} thing to fix", count=fix) if fix == 1 else t("{count} things to fix", count=fix)
    return f"{fix_text}, {notice_text}."


def render_plain(report) -> str:
    """The whole plain page for one report."""
    broken = _fold(report.broken)
    undetermined = _fold(report.undetermined)
    warnings = _fold(report.warnings)
    lines = [_verdict(len(broken), len(undetermined) + len(warnings), report.ok_count)]
    if len(lines[0]) and not broken and not undetermined and not warnings:
        return lines[0]
    if broken:
        lines += ["", t("To fix:")]
        for number, (outcome, ids) in enumerate(broken, 1):
            lines += _entry(number, outcome, ids)
    if warnings:
        # One line for each; only the ones marked as worth it carry their why and fix, the rest keep them for -v.
        lines += ["", t("Worth knowing:")]
        for outcome, ids in warnings:
            lines += _entry(None, outcome, ids) if outcome.shown else [f"  - {outcome.message}{_counts(ids)}"]
    if undetermined:
        lines += ["", t("Could not be checked right now:")]
        for outcome, ids in undetermined:
            lines += _entry(None, outcome, ids)
    lines += ["", t("({count} checks passed)", count=report.ok_count)]
    return "\n".join(lines)
