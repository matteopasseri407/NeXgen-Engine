"""`nexgen local status|use|stop`: the three verbs over the machine's one local model.

One job: turn `model_slot` outcomes into what a person or a bot reads. `--json` always prints one
valid JSON object on stdout, errors included; without it a short line says the same. Nothing here
asks a question or reads stdin.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Callable

from nexgen_core.i18n import t

from .. import model_slot
from ..model_slot import Outcome
from ..models_config import ModelsConfigError, ModelSpec, load_models


def _emit(args: argparse.Namespace, outcome: Outcome, text: Callable[[dict], str]) -> int:
    """Print the outcome as JSON or as one line; the exit code is the outcome's."""
    payload = outcome.payload
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False))
    elif payload.get("ok"):
        print(text(payload))
    else:
        print(payload["message"], file=sys.stderr)
        for line in payload.get("log_tail") or []:
            print(f"  | {line}", file=sys.stderr)
    return outcome.code


def _run(args: argparse.Namespace, act: Callable[[list[ModelSpec]], Outcome], text: Callable[[dict], str]) -> int:
    """Load the declaration, act on it, report; a broken declaration is its own outcome."""
    try:
        outcome = act(load_models())
    except ModelsConfigError as exc:
        outcome = Outcome.failure(model_slot.EXIT_INVALID, exc.code, exc.message)
    return _emit(args, outcome, text)


def _status_text(payload: dict) -> str:
    lines = []
    for model in payload["models"]:
        state = t("answering") if model["responding"] else t("down")
        mark = t(" (in use)") if model["in_use"] else ""
        lines.append(f"{model['name']}: {state}{mark}")
    use = payload["in_use"]
    if use:
        lines.append(t("In use: {model} until {until}", model=use["model"], until=model_slot.clock(use["until"])))
    lines.extend(t("Problem: {problem}", problem=problem) for problem in payload["problems"])
    return "\n".join(lines)


def _use_text(payload: dict) -> str:
    until = model_slot.clock(payload["until"])
    if payload["action"] == "started":
        return t("{model} is running, in use until {until}", model=payload["model"], until=until)
    return t("{model} renewed, in use until {until}", model=payload["model"], until=until)


def cmd_status(args: argparse.Namespace) -> int:
    return _run(args, model_slot.status, _status_text)


def _plan_text(payload: dict) -> str:
    """One line for a dry run: what would happen, nothing happened."""
    if "model" not in payload:
        return t("Would stop: {names}", names=", ".join(payload["would_stop"]) or t("nothing is running"))
    if payload["action"] == "would-start":
        line = t("Would start {model}", model=payload["model"])
    else:
        line = t("Would keep {model} running", model=payload["model"])
    if payload["would_stop"]:
        line += t(" and stop: {names}", names=", ".join(payload["would_stop"]))
    return line


def cmd_use(args: argparse.Namespace) -> int:
    if not 1 <= args.minutes <= 1440:
        outcome = Outcome.failure(model_slot.EXIT_INVALID, "invalid_minutes", t("--minutes must be from 1 to 1440"))
        return _emit(args, outcome, lambda payload: "")
    if getattr(args, "dry_run", False):
        return _run(args, lambda specs: model_slot.use_plan(specs, args.model, args.minutes, force=args.force), _plan_text)
    return _run(args, lambda specs: model_slot.use(specs, args.model, args.minutes, force=args.force), _use_text)


def cmd_stop(args: argparse.Namespace) -> int:
    if getattr(args, "dry_run", False):
        return _run(args, model_slot.stop_plan, _plan_text)
    return _run(args, model_slot.stop, lambda payload: t("Stopped: {names}", names=", ".join(payload["stopped"]) or t("nothing was running")))
