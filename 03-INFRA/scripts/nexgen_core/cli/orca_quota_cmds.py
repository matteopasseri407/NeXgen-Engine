"""The verb `nexgen orca quota`: the check with no model that stands in front of an automation.

One job: turn `orca_quota`'s answer into an exit code a precheck reads. 0 starts the run, 1 skips it.
When the quota is unknown the main automation starts and its reserve twin does not. A name Orca does not list
exits 2, with or without `--missing`, so a typo starts nothing.
"""
from __future__ import annotations

import sys
from datetime import date

from nexgen_core import orca_quota
from nexgen_core.checks.orca_checks import _binary
from nexgen_core.cli import machine_out
from nexgen_core.i18n import detect_language, t

_STATES = {"ask": "state to ask", "daily": "state divided", "free": "state free"}
_PACE = {"too_early": "too early to tell", "runs_out": "runs out before renewal", "lasts": "reaches renewal"}


def _fmt(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return text.replace(".", ",") if detect_language() == "it" else text


def _dates(text: str | None) -> list[str]:
    return sorted({date.fromisoformat(part.strip()).isoformat() for part in (text or "").split(",") if part.strip()})


def _say_numbers(provider: str, room: bool, used: dict[str, float]) -> str:
    return t("{provider} has quota ({numbers})." if room else "{provider} is out of quota ({numbers}).", provider=provider, numbers=", ".join(f"{window} {percent:g}%" for window, percent in used.items()))


def _state() -> dict:
    state, damaged = orca_quota.load_state()
    if damaged:
        print(t("The quota state file could not be read; starting from the current reading."), file=sys.stderr)
    return state


def _assess(args, state, mode, key, found, now, changed):
    keep, off, answer, win = float((state.get("pace") or {}).get("keep", 0)), (state.get("pace") or {}).get("days_off") or [], None, None
    if mode == "daily":
        answer = orca_quota.daily_answer(state["agents"].setdefault(orca_quota.agent_key(key), {}), found, args.below, keep, off)
        changed, win = changed or answer["changed"], answer.get("window")
    return answer, orca_quota.outlook(found, now, win, keep, off), changed


def _summary_plan(args, state, mode, key, raw, now, changed):
    provider = orca_quota._SHOWN.get(key, (key,))[0]
    found = {name: info for name, info in raw.items() if info.get("resets") and orca_quota.to_local(info["resets"]) > now}
    if not any(name in orca_quota.LONG or (info.get("minutes") or 0) > 1440 for name, info in found.items()):
        return {"provider": provider, "known": False, "state": mode, "ask": False}, t("{provider}: quota unknown", provider=provider), changed
    answer, (win, days, runs, label), changed = _assess(args, state, mode, key, found, now, changed)
    renews = {name: orca_quota.to_local(info["resets"]).date().isoformat() for name, info in found.items()}
    numbers = ", ".join(f"{name} {_fmt(info['used'])}%" for name, info in found.items())
    line = t("{provider}: {state}; used {numbers}; renews {renews}", provider=provider, state=t(_STATES[mode]), numbers=numbers, renews=", ".join(f"{name} {day}" for name, day in renews.items()))
    item = {"provider": provider, "known": True, "state": mode, "ask": mode == "ask" and runs is True, "renews": renews, "windows": {name: info["used"] for name, info in found.items()}, "used": (found.get(win) or {}).get("used"), "window": win, "days": days, "runs_out": runs, "pace": label}
    if answer and "cap" in answer:
        left = 0.0 if answer["reason"] == "excluded" else answer["left"]
        line += "; " + t("today's cap {cap}%; {left}% left today", cap=_fmt(answer["cap"]), left=_fmt(left))
        item.update(cap=answer["cap"], left=left, daily=answer)
        line += "; " + t("today is an excluded day") if answer["reason"] == "excluded" else ""
    return item, line + "; " + t("{days} days to renewal; pace: {pace}", days=days, pace=t(_PACE[label])), changed


def _summary(args) -> int:
    plans, state, now = orca_quota.readings(_binary()), _state(), orca_quota.local_now()
    changed = orca_quota.refresh(state, plans, now)
    if not plans:
        if changed:
            orca_quota.save_state(state)
        if args.json:
            machine_out.emit({"ok": True, "changed": changed, "known": False, "ask": False, "providers": {}})
        else:
            print(t("Quota unknown: Orca did not answer."))
        return 0
    mode, lines, providers = orca_quota.pace_state(state), [], {}
    for key, raw in plans.items():
        item, line, changed = _summary_plan(args, state, mode, key, raw, now, changed)
        providers[key], _ = item, lines.append(line)
    if changed:
        orca_quota.save_state(state)
    if args.json:
        machine_out.emit({"ok": True, "changed": changed, "known": True, "ask": any(item["ask"] for item in providers.values()), "providers": providers})
    else:
        print("\n".join(lines))
    return 0


def cmd_orca_quota(args) -> int:
    if args.provider is None:
        return _summary(args)
    plans = orca_quota.readings(_binary())
    try:
        found = orca_quota.pick(plans, args.provider) if plans is not None else None
    except orca_quota.UnknownProvider as mistake:
        print(t("Unknown provider '{provider}': use one of {names}.", provider=args.provider, names=", ".join(mistake.valid)), file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": False, "changed": False, "provider": args.provider, "valid": mistake.valid})
        return 2
    state, now = _state(), orca_quota.local_now()
    changed, parsed = orca_quota.refresh(state, plans, now), []
    if args.days_off is not None:
        try:
            parsed = [day for day in _dates(args.days_off) if day >= now.date().isoformat()]
        except ValueError:
            print(t("Day off must be a date like 2026-12-28: {value}", value=args.days_off), file=sys.stderr)
            return 2
    if args.pace:
        keep, off = (float(args.keep or 0), parsed) if args.pace == "daily" else (0.0, [])
        pace = state["pace"] = {"mode": args.pace, "keep": keep, "days_off": off, "plan": orca_quota.agent_key(args.provider), "window": None, "resets_at": None}
        pace["window"], pace["resets_at"] = orca_quota.anchor(found or {}, now, keep, off)
        orca_quota.save_state(state)
        changed = True
    used = None if not found else {name: info["used"] for name, info in found.items()}
    if used is None:
        print(t("Quota of {provider} unknown: the main automation runs, not the reserve.", provider=args.provider), file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": True, "changed": changed, "provider": args.provider, "known": False, "has_quota": True, "below": args.below, "windows": {}, "state": orca_quota.pace_state(state), "ask": False})
        return 0 if not args.missing else 1
    answer, (_, _, runs, _), changed = _assess(args, state, orca_quota.pace_state(state), args.provider, found, now, changed)
    if changed:
        orca_quota.save_state(state)
    room = (answer["reason"] == "ok" if answer else True) and orca_quota.has_room(used, args.below)
    code = 0 if room != args.missing else 1
    if args.json:
        machine_out.emit({"ok": True, "changed": changed, "provider": args.provider, "known": True, "has_quota": room, "below": args.below, "windows": used, "state": orca_quota.pace_state(state), "ask": orca_quota.pace_state(state) == "ask" and runs is True, **({"daily": answer} if answer else {})})
    elif answer and answer["reason"] == "excluded":
        print(t("{provider}: today is an excluded day.", provider=args.provider))
    elif answer and answer["reason"] == "over":
        print(t("{provider}: the share for today is over: {cap}%, used {used}%; tomorrow it reaches {tomorrow}%.", provider=args.provider,
                cap=_fmt(answer["cap"]), used=_fmt(answer["used"]), tomorrow=_fmt(answer["tomorrow"], 0)))
    else:
        print(_say_numbers(args.provider, room, used))
    return code


def register(orca_verbs) -> None:
    q = orca_verbs.add_parser("quota", help=t("Exit 0 while a provider has quota, 2 for an unknown name; for an automation"))
    q.add_argument("provider", nargs="?", help=t("Whose plan to read, such as claude, codex or opencode-go"))
    q.add_argument("--below", type=float, default=orca_quota.BELOW,
                   help=t("Out of quota when any window reaches this percent (default: 95)"))
    q.add_argument("--missing", action="store_true",
                   help=t("The opposite: exit 0 only when the provider is out of quota"))
    q.add_argument("--pace", choices=("daily", "free"), help=t("Record the person's answer for this computer: daily to divide, free to run to the limit"))
    q.add_argument("--keep", type=float, help=t("Percent kept for you, outside the daily split (default: 0)"))
    q.add_argument("--days-off", help=t("Excluded days as comma-separated ISO dates, like 2026-12-28"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_quota)
