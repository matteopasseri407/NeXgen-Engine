"""`nexgen local work <list.json> --space <folder>`: the command line of the work round.

One job: check everything that can be checked before the first message (folder, list, bot, settings), take
this computer's one seat for a run, call `work.run` and print the outcome like the other `nexgen local` verbs.
"""
from __future__ import annotations

import argparse
import functools
import sys
from pathlib import Path

from nexgen_core.i18n import t

from .. import model_slot, work, work_bot, work_guard, work_list
from ..config import lane_state_dir
from ..model_slot import Outcome
from ..models_config import ModelsConfigError
from .models import emit


def _say(args: argparse.Namespace):
    """Progress goes to stderr under `--json`, so that stdout stays one JSON document."""
    return functools.partial(print, flush=True, file=sys.stderr if args.json else sys.stdout)


def _outcome(args: argparse.Namespace) -> Outcome:
    if args.stop:
        if not args.dry_run:
            work_guard.stop_file().parent.mkdir(parents=True, exist_ok=True)
            work_guard.stop_file().touch()
        return Outcome(model_slot.EXIT_OK, {"ok": True, "stop_asked": True, "dry_run": args.dry_run})
    if not args.list or not args.space:
        raise work_list.WorkError("usage", t("Give the list and `--space <folder>`, or `--stop`"))
    rules = work_guard.settings()
    until = work_guard.end_time(args.until) if args.until else None
    space = work.check_space(Path(args.space).expanduser())
    path = Path(args.list).expanduser().resolve()
    jobs = work_list.load(path, space)
    results = Path(args.results).expanduser().resolve() if args.results else path.with_suffix(".results.jsonl")
    if results.is_relative_to(space):
        raise work_list.WorkError("results_in_space", t("The results file must be outside the work folder"))
    bot = args.bot or rules.bot
    if not bot:
        raise work_list.WorkError("no_bot", t("Say which bot works: `--bot <name>`, or `work.bot` in the models file"))
    work_bot.check_bot(bot)
    notes = work_guard.unmeasured(rules)
    if args.dry_run:
        return Outcome(model_slot.EXIT_OK, {
            "ok": True, "dry_run": True, "bot": bot, "results": str(results), "notes": notes,
            "jobs": [job.name for job in jobs if job.name not in work.finished(results)],
            "would_stop": work_guard.reason_to_stop(rules, until)})
    return _round(args, space, jobs, results, rules, until, bot, notes)


def _round(args, space, jobs, results, rules, until, bot, notes) -> Outcome:
    from filelock import FileLock, Timeout

    lane_state_dir().mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(lane_state_dir() / "work.lock"), timeout=0):
            work_guard.stop_file().unlink(missing_ok=True)
            say = _say(args)
            for note in notes:
                say(note)
            records = work.run(space, jobs, results, rules, until, functools.partial(work_bot.ask, bot), say)
    except Timeout:
        return Outcome.failure(model_slot.EXIT_BUSY, "work_busy", t("Another run is already working on this computer"))
    left = [job.name for job in jobs if job.name not in work.finished(results)]
    failed = any(row["outcome"] != "done" for row in records)
    code = model_slot.EXIT_BUSY if left else model_slot.EXIT_FAILED if failed else model_slot.EXIT_OK
    return Outcome(code, {"ok": True, "jobs": records, "left": left, "results": str(results)})


def _text(payload: dict) -> str:
    if "stop_asked" in payload:
        return t("Stop asked: the run ends before its next message")
    if payload.get("dry_run"):
        would = payload["would_stop"]
        return "\n".join([t("Bot {bot}; jobs to do: {jobs}", bot=payload["bot"], jobs=", ".join(payload["jobs"]) or "-"),
                          *([t("It would stop now: {reason}", reason=would)] if would else [])])
    count = sum(row["outcome"] == "done" for row in payload["jobs"])
    return t("{done} of {tried} jobs committed, {left} still to do. Results: {path}\nRead every difference before "
             "accepting it; nothing was pushed.", done=count, tried=len(payload["jobs"]), left=len(payload["left"]),
             path=payload["results"])


def cmd_work(args: argparse.Namespace) -> int:
    try:
        outcome = _outcome(args)
    except (work_list.WorkError, ModelsConfigError) as exc:
        outcome = Outcome.failure(model_slot.EXIT_INVALID, exc.code, exc.message)
    return emit(args, outcome, _text)


def register(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("work", help=t("the local model does a list of jobs; only proven work is committed"))
    parser.add_argument("list", nargs="?", help=t("JSON file with the jobs (docs/local-models.md)"))
    parser.add_argument("--space", help=t("clean git folder, on its own branch, where the model writes"))
    parser.add_argument("--bot", help=t("Orca bot of the local model (default: work.bot in the models file)"))
    parser.add_argument("--results", help=t("JSON lines file of the outcomes (default: beside the list)"))
    parser.add_argument("--until", help=t("start no turn after this time (HH:MM or ISO date and time)"))
    parser.add_argument("--stop", action="store_true", help=t("ask the run under way to stop"))
    parser.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(func=cmd_work)
