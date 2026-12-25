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


def _fmt(value: float, digits: int = 2) -> str:
    text = f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return text.replace(".", ",") if detect_language() == "it" else text


def _dates(text: str | None) -> list[str]:
    return sorted({date.fromisoformat(part.strip()).isoformat() for part in (text or "").split(",") if part.strip()})


def _say_numbers(provider: str, room: bool, used: dict[str, float]) -> str:
    numbers = ", ".join(f"{window} {percent:g}%" for window, percent in used.items())
    return t("{provider} has quota ({numbers}).", provider=provider, numbers=numbers) if room \
        else t("{provider} is out of quota ({numbers}).", provider=provider, numbers=numbers)


def _state() -> dict:
    state, damaged = orca_quota.load_state()
    if damaged:
        print(t("The quota state file could not be read; starting from the current reading."), file=sys.stderr)
    return state


def _summary(args) -> int:
    plans = orca_quota.readings(_binary())
    state = _state()
    if not plans:
        if args.json:
            machine_out.emit({"ok": True, "changed": False, "known": False, "providers": {}})
        else:
            print(t("Quota unknown: Orca did not answer."))
        return 0
    now, lines, providers, changed = orca_quota.local_now(), [], {}, False
    for key, found in plans.items():
        provider = orca_quota._SHOWN.get(key, (key,))[0]
        entry = state["agents"].get(orca_quota.agent_key(key))
        if not found or any(not info.get("resets") or orca_quota.to_local(info["resets"]) <= now
                            for info in found.values()):
            lines.append(t("{provider}: quota unknown", provider=provider))
            providers[key] = {"provider": provider, "known": False}
            continue
        renews = {name: orca_quota.to_local(info["resets"]).date().isoformat() for name, info in found.items()}
        numbers = ", ".join(f"{name} {_fmt(info['used'])}%" for name, info in found.items())
        line = t("{provider}: used {numbers}; renews {renews}", provider=provider, numbers=numbers,
                 renews=", ".join(f"{name} {day}" for name, day in renews.items()))
        item = {"provider": provider, "known": True, "renews": renews,
                "windows": {name: info["used"] for name, info in found.items()}}
        if entry and entry.get("daily"):
            answer = orca_quota.daily_answer(entry, found, args.below)
            changed = changed or answer["changed"]
            if "cap" in answer:
                left = 0.0 if answer["reason"] == "excluded" else answer["left"]
                line += "; " + t("today's cap {cap}%; {left}% left today", cap=_fmt(answer["cap"]), left=_fmt(left))
                if answer["reason"] == "excluded":
                    line += "; " + t("today is an excluded day")
            item["daily"] = answer
        else:
            line += "; " + t("daily off")
        lines.append(line)
        providers[key] = item
    if changed:
        orca_quota.save_state(state)
    if args.json:
        machine_out.emit({"ok": True, "changed": changed, "known": True, "providers": providers})
    else:
        print("\n".join(lines))
    return 0


def cmd_orca_quota(args) -> int:
    if args.provider is None:
        return _summary(args)
    try:
        found = orca_quota.readings(_binary(), args.provider)
    except orca_quota.UnknownProvider as mistake:
        print(t("Unknown provider '{provider}': use one of {names}.", provider=args.provider,
                names=", ".join(mistake.valid)), file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": False, "changed": False, "provider": args.provider, "valid": mistake.valid})
        return 2
    state = _state()
    if args.daily:
        try:
            parsed = _dates(args.days_off)
        except ValueError:
            print(t("Day off must be a date like 2026-12-28: {value}", value=args.days_off), file=sys.stderr)
            return 2
        entry = state["agents"].setdefault(orca_quota.agent_key(args.provider), {})
        if args.daily == "on" and not entry.get("daily"):
            entry.update(day=None, windows={}, keep=0.0, days_off=[])
        if args.daily == "on":
            if args.keep is not None:
                entry["keep"] = float(args.keep)
            if args.days_off is not None:
                entry["days_off"] = parsed
        entry["daily"] = args.daily == "on"
        orca_quota.save_state(state)
    else:
        entry = state["agents"].get(orca_quota.agent_key(args.provider))
    used = None if found is None else {name: info["used"] for name, info in found.items()}
    if used is None:
        print(t("Quota of {provider} unknown: the main automation runs, not the reserve.", provider=args.provider),
              file=sys.stderr)
        if args.json:
            machine_out.emit({"ok": True, "changed": False, "provider": args.provider, "known": False,
                              "has_quota": True, "below": args.below, "windows": {}})
        return 0 if not args.missing else 1
    answer = None
    if entry and entry.get("daily"):
        answer = orca_quota.daily_answer(entry, found, args.below)
        if answer["changed"]:
            orca_quota.save_state(state)
        room = answer["reason"] == "ok" and orca_quota.has_room(used, args.below)
    else:
        room = orca_quota.has_room(used, args.below)
    code = 0 if room != args.missing else 1
    if args.json:
        machine_out.emit({"ok": True, "changed": bool(answer and answer["changed"]), "provider": args.provider,
                          "known": True, "has_quota": room, "below": args.below, "windows": used,
                          **({"daily": answer} if answer else {})})
    elif answer and answer["reason"] == "excluded":
        print(t("{provider}: today is an excluded day.", provider=args.provider))
    elif answer and answer["reason"] == "over":
        print(t("{provider}: the share for today is over: {cap}%, used {used}%; tomorrow it reaches {tomorrow}%.",
                provider=args.provider, cap=_fmt(answer["cap"]), used=_fmt(answer["used"]),
                tomorrow=_fmt(answer["tomorrow"], 0)))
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
    q.add_argument("--daily", choices=("on", "off"), help=t("Split the quota by the days left: on or off (default: off)"))
    q.add_argument("--keep", type=float, help=t("Percent kept for you, outside the daily split (default: 0)"))
    q.add_argument("--days-off", help=t("Excluded days as comma-separated ISO dates, like 2026-12-28"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_orca_quota)
