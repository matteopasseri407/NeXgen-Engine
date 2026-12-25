"""The verb `nexgen orca quota`: the check with no model that stands in front of an automation.

One job: say what `orca_quota` reads and `orca_pace` works out, as an exit code a precheck reads and as the
picture an agent reads. 0 starts the run, 1 skips it. When the quota is unknown the main automation starts and
its reserve twin does not. A name Orca does not list exits 2, with or without `--missing`, so a typo starts
nothing. The question for the person is written here, so no agent has to do a sum.
"""
from __future__ import annotations

import sys
from datetime import date

from nexgen_core import orca_pace, orca_quota
from nexgen_core.checks.orca_checks import _binary
from nexgen_core.cli import machine_out
from nexgen_core.i18n import detect_language, t

_STATES = {"ask": "state to ask", "daily": "state divided", "free": "state free"}
_PACES = {None: ("too_early", "too early to tell"), True: ("runs_out", "runs out before renewal"),
          False: ("lasts", "reaches renewal")}


def _number(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}"
    if digits:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",") if detect_language() == "it" else text


def _way_out() -> str:
    """What an unknown quota means and what the person or the agent can do about it."""
    return t("Unknown does not mean the plan is used up, nor that it has room: open Orca, check that the plan's "
             "account is signed in there, then run 'nexgen orca quota' again.")


def _load_state() -> dict:
    state, damaged = orca_pace.load_state()
    if damaged:
        print(t("The quota state file could not be read; starting from the current reading."), file=sys.stderr)
    return state


def _question(provider: str, windows: dict, ahead: orca_pace.Forecast) -> str:
    """The sentence to put to the person, and under it the command for each answer."""
    used = windows[ahead.window]["used"]
    left = t("1 day left") if ahead.days == 1 else t("{days} days left", days=ahead.days)
    fields = {"provider": provider, "used": _number(used), "left": left,
              "share": _number(max(100 - used, 0) / ahead.days, 1)}
    if ahead.window == "monthly":
        asked = t("{provider}: {used}% of the month used, {left}. Divide what remains, about {share}% a day, "
                  "or run until it is gone?", **fields)
    else:
        asked = t("{provider}: {used}% of the week used, {left}. Divide what remains, about {share}% a day, "
                  "or run until it is gone?", **fields)
    command = f"nexgen orca quota {provider} --pace"
    return f"{asked}\n{command} daily\n{command} free"


def _today(state: dict, provider: str, windows: dict, below: float) -> tuple[dict | None, bool]:
    """Today's share when this subscription is divided, and whether the day's memory was written."""
    entry = orca_pace.answer_for(state, provider)
    if not entry or entry["mode"] != "daily":
        return None, False
    now = orca_pace.local_now()
    changed = orca_pace.open_day(entry, windows, now)
    return orca_pace.today_share(entry, windows, now, below), changed


def _ahead(state: dict, provider: str, windows: dict) -> orca_pace.Forecast:
    entry = orca_pace.answer_for(state, provider) or {"keep": 0.0, "days_off": []}
    return orca_pace.forecast(windows, orca_pace.local_now(), entry["keep"], entry["days_off"])


def _plan_picture(state: dict, provider: str, read: dict, below: float) -> tuple[dict, bool]:
    """Everything the summary says about one plan, and whether the state was written."""
    mode, now = orca_pace.mode_of(state, provider), orca_pace.local_now()
    if not orca_pace.long_windows(read, now):
        return {"provider": provider, "known": False, "state": mode, "ask": False}, False
    windows = orca_pace.open_windows(read, now)
    share, changed = _today(state, provider, windows, below)
    ahead = _ahead(state, provider, windows)
    item = {"provider": provider, "known": True, "state": mode, "ask": mode == "ask" and ahead.runs_out is True,
            "renews": {name: orca_pace.to_local(info["resets"]).date().isoformat() for name, info in windows.items()},
            "windows": {name: info["used"] for name, info in windows.items()},
            "window": ahead.window, "used": windows[ahead.window]["used"], "days": ahead.days,
            "runs_out": ahead.runs_out, "pace": _PACES[ahead.runs_out][0]}
    if share and "cap" in share:
        item.update(cap=share["cap"], left=0.0 if share["reason"] == "excluded" else share["left"], daily=share)
    if item["ask"]:
        item["question"] = _question(provider, windows, ahead)
    return item, changed


def _plan_line(item: dict) -> str:
    """One plan of the picture as a person reads it, with the question under it when one is due."""
    if not item["known"]:
        return t("{provider}: quota unknown", provider=item["provider"])
    parts = [t("{provider}: {state}; used {numbers}; renews {renews}", provider=item["provider"],
               state=t(_STATES[item["state"]]),
               numbers=", ".join(f"{name} {_number(used)}%" for name, used in item["windows"].items()),
               renews=", ".join(f"{name} {day}" for name, day in item["renews"].items()))]
    if "cap" in item:
        parts.append(t("today's cap {cap}%; {left}% left today", cap=_number(item["cap"]),
                       left=_number(item["left"])))
        if item["daily"]["reason"] == "excluded":
            parts.append(t("today is an excluded day"))
    pace = t(_PACES[item["runs_out"]][1])
    if item["runs_out"]:
        pace += f" ({item['window']})"
    parts.append(t("{days} days to renewal; pace: {pace}", days=item["days"], pace=pace))
    line = "; ".join(parts)
    return f"{line}\n{item['question']}" if "question" in item else line


def _summary(args) -> int:
    """The picture of every plan; it always exits 0."""
    plans, state, now = orca_quota.readings(_binary()), _load_state(), orca_pace.local_now()
    changed = orca_pace.expire(state, plans, now)
    providers, lines, blind = {}, [], False
    for key, read in (plans or {}).items():
        item, written = _plan_picture(state, orca_quota.shown_name(key), read, args.below)
        providers[key], changed = item, changed or written
        if read:
            lines.append(_plan_line(item))
            blind = blind or not item["known"]
    if changed:
        orca_pace.save_state(state)
    if args.json:
        machine_out.emit({"ok": True, "changed": changed, "known": bool(plans),
                          "ask": any(item["ask"] for item in providers.values()), "providers": providers})
    else:
        nothing = t("Quota unknown: Orca has no reading for any plan.") if plans else t("Quota unknown: Orca did not answer.")
        print("\n".join(lines) or nothing)
        if blind or not lines:
            print(_way_out())
    return 0


def _days_off(text: str | None, today: str) -> list[str]:
    """The excluded days still to come; ValueError for anything that is not a date."""
    days = {date.fromisoformat(part.strip()).isoformat() for part in (text or "").split(",") if part.strip()}
    return sorted(day for day in days if day >= today)


def _record(args, state: dict, read: dict) -> bool:
    """Write down the person's answer for this subscription; False for an unreadable day off."""
    now = orca_pace.local_now()
    try:
        days_off = _days_off(args.days_off, now.date().isoformat())
    except ValueError:
        print(t("Day off must be a date like 2026-12-28: {value}", value=args.days_off), file=sys.stderr)
        return False
    divided = args.pace == "daily"
    orca_pace.record(state, args.provider, args.pace, float(args.keep or 0) if divided else 0.0,
                     days_off if divided else [], read, now)
    return True


def _say_verdict(provider: str, room: bool, used: dict[str, float], share: dict | None) -> None:
    """The one line a person reads after the check of a single plan."""
    if share and share["reason"] == "excluded":
        print(t("{provider}: today is an excluded day.", provider=provider))
    elif share and share["reason"] == "over":
        print(t("{provider}: the share for today is over: {cap}%, used {used}%; tomorrow it reaches {tomorrow}%.",
                provider=provider, cap=_number(share["cap"]), used=_number(share["used"]),
                tomorrow=_number(share["tomorrow"], 0)))
    else:
        numbers = ", ".join(f"{window} {percent:g}%" for window, percent in used.items())
        print(t("{provider} has quota ({numbers}).", provider=provider, numbers=numbers) if room
              else t("{provider} is out of quota ({numbers}).", provider=provider, numbers=numbers))


def _check(args, state: dict, read: dict, changed: bool) -> int:
    """The exit code for one plan with a reading, and what goes with it."""
    used = {name: info["used"] for name, info in read.items()}
    share, written = _today(state, args.provider, read, args.below)
    if changed or written:
        orca_pace.save_state(state)
    room = (not share or share["reason"] == "ok") and orca_quota.has_room(used, args.below)
    if args.json:
        mode, ahead = orca_pace.mode_of(state, args.provider), _ahead(state, args.provider, read)
        answer = {"ok": True, "changed": changed or written, "provider": args.provider, "known": True,
                  "has_quota": room, "below": args.below, "windows": used, "state": mode,
                  "ask": mode == "ask" and ahead.runs_out is True}
        if share:
            answer["daily"] = share
        if answer["ask"]:
            answer["question"] = _question(args.provider, read, ahead)
        machine_out.emit(answer)
    else:
        _say_verdict(args.provider, room, used, share)
    return 0 if room != args.missing else 1


def _unknown(args, state: dict, changed: bool) -> int:
    """Nothing to read: never a refusal for the main automation."""
    if changed:
        orca_pace.save_state(state)
    print(t("Quota of {provider} unknown: the main automation runs, not the reserve.", provider=args.provider),
          file=sys.stderr)
    print(_way_out(), file=sys.stderr)
    if args.json:
        machine_out.emit({"ok": True, "changed": changed, "provider": args.provider, "known": False,
                          "has_quota": True, "below": args.below, "windows": {},
                          "state": orca_pace.mode_of(state, args.provider), "ask": False})
    return 1 if args.missing else 0


def cmd_orca_quota(args) -> int:
    if args.provider is None:
        return _summary(args)
    plans = orca_quota.readings(_binary())
    try:
        read = orca_quota.pick(plans, args.provider) if plans is not None else {}
    except orca_quota.UnknownProvider as mistake:
        print(t("Unknown provider '{provider}': use one of {names}.", provider=args.provider,
                names=", ".join(mistake.valid)), file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": False, "changed": False, "provider": args.provider, "valid": mistake.valid})
        return 2
    state = _load_state()
    changed = orca_pace.expire(state, plans, orca_pace.local_now())
    if args.pace:
        if not _record(args, state, read):
            return 2
        changed = True
    return _check(args, state, read, changed) if read else _unknown(args, state, changed)


def register(orca_verbs) -> None:
    q = orca_verbs.add_parser("quota", help=t("Exit 0 while a provider has quota, 2 for an unknown name; for an automation"))
    q.add_argument("provider", nargs="?", help=t("Whose plan to read, such as claude, codex or opencode-go"))
    q.add_argument("--below", type=float, default=orca_quota.BELOW,
                   help=t("Out of quota when any window reaches this percent (default: 95)"))
    q.add_argument("--missing", action="store_true",
                   help=t("The opposite: exit 0 only when the provider is out of quota"))
    q.add_argument("--pace", choices=("daily", "free"), help=t("Record the person's answer for this plan: daily to divide, free to run to the limit"))
    q.add_argument("--keep", type=float, help=t("Percent kept for you, outside the daily split (default: 0)"))
    q.add_argument("--days-off", help=t("Excluded days as comma-separated ISO dates, like 2026-12-28"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_quota)
