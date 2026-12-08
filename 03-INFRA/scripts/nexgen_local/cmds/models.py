"""`nexgen local status|use|stop`: the verbs that run the machine's local models.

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


def _remedy(error: str) -> str:
    """The next thing to do for each way a `nexgen local` command fails."""
    return {
        "no_models_file": t("Declare a model with `nexgen local add <name> --model <file>`"),
        "invalid_config": t("Correct the declaration file; docs/local-models.md shows a valid example"),
        "cannot_edit": t("Edit the declaration file by hand"),
        "unknown_model": t("Run `nexgen local list` and use a declared name"),
        "busy": t("Try again after the time shown"),
        "use_in_progress": t("Try again in a minute"),
        "stop_failed": t("Stop that model yourself, then run `nexgen local status`"),
        "start_failed": t("Read the last log lines, correct the declaration and try again"),
        "program_missing": t("Install the engine, or give the full path of llama-server, strata or unsloth in `program`"),
        "source_missing": t("Open Strata or Unsloth Studio, save the model's settings there, and check `profile` or `model`"),
        "key_missing": t("Create an API key in Unsloth Studio, then `nexgen secret set <NAME>` with the name in `api_key_env`"),
        "model_file_missing": t("Give the path of a GGUF file that exists on this machine"),
        "insufficient_memory": t("Lower `ctx` or `gpu_layers`, or use a smaller model file"),
        "port_busy": t("Free the port, or give this model another `port`"),
        "model_running": t("Run `nexgen local stop` first"),
        "already_declared": t("Run `nexgen local remove <name>` first, or pick another name"),
    }.get(error, t("Correct the command; `nexgen local <verb> --help` lists the options"))


def emit(args: argparse.Namespace, outcome: Outcome, text: Callable[[dict], str]) -> int:
    """Print the outcome as JSON or as one line; the exit code is the outcome's."""
    payload = outcome.payload
    if not payload.get("ok"):
        payload.setdefault("remedy", _remedy(payload["error"]))
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False))
    elif payload.get("ok"):
        print("\n".join([text(payload), *payload.get("notes", [])]))
    else:
        print(payload["message"], file=sys.stderr)
        print(payload["remedy"], file=sys.stderr)
        for line in payload.get("log_tail") or []:
            print(f"  | {line}", file=sys.stderr)
    return outcome.code


def _run(args: argparse.Namespace, act: Callable[[list[ModelSpec]], Outcome], text: Callable[[dict], str]) -> int:
    """Load the declaration, act on it, report; a broken declaration is its own outcome."""
    try:
        outcome = act(load_models())
    except ModelsConfigError as exc:
        outcome = Outcome.failure(model_slot.EXIT_INVALID, exc.code, exc.message)
    return emit(args, outcome, text)


def _status_text(payload: dict) -> str:
    lines = []
    for model in payload["models"]:
        state = t("answering") if model["responding"] else t("down")
        mark = t(" (in use)") if model["in_use"] else ""
        took = model.get("last_start_seconds")
        if took is not None:
            mark += t(", last start took {seconds} s", seconds=took)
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
        return emit(args, outcome, lambda payload: "")
    if getattr(args, "dry_run", False):
        return _run(args, lambda specs: model_slot.use_plan(specs, args.model, args.minutes, force=args.force), _plan_text)
    say = None if args.json else lambda line: print(line, flush=True)
    return _run(args, lambda specs: model_slot.use(specs, args.model, args.minutes, force=args.force, say=say),
                _use_text)


def cmd_stop(args: argparse.Namespace) -> int:
    if getattr(args, "dry_run", False):
        return _run(args, model_slot.stop_plan, _plan_text)
    return _run(args, model_slot.stop, lambda payload: t("Stopped: {names}", names=", ".join(payload["stopped"]) or t("nothing was running")))
