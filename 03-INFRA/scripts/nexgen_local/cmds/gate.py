"""`nexgen local gate ...`: the verbs of the gate in front of the local models.

One job: turn the command line into one call of `nexgen_local.gate` and print its
outcome the way every other `nexgen local` verb does. `run` is the long one: it serves
until stopped, and it is what the hidden logon entry starts.
"""
from __future__ import annotations

import argparse
import sys

from nexgen_core.i18n import t

from .. import gate, gate_startup, model_slot
from ..model_slot import Outcome
from ..models_config import ModelsConfigError, load_models
from .models import emit


def _run(args: argparse.Namespace, act, text) -> int:
    """Load the declaration, act on it, report; a broken declaration is its own outcome."""
    try:
        outcome = act(load_models())
    except ModelsConfigError as exc:
        outcome = Outcome.failure(model_slot.EXIT_INVALID, exc.code, exc.message)
    return emit(args, outcome, text)


def _status_text(payload: dict) -> str:
    lines = [t("The gate runs (pid {pid})", pid=payload["pid"]) if payload["running"] else t("The gate is not running")]
    for row in payload["models"]:
        state = t("model answering") if row["model_answering"] else t("model down")
        if row["gate_port"] is None:
            lines.append(f"{row['name']}: {state}")
            continue
        where = t("gate on {port}", port=row["gate_port"]) if row["listening"] else t(
            "gate port {port} closed", port=row["gate_port"])
        tools = t(", tools {names}", names=", ".join(row["tools"])) if row["tools"] else ""
        lines.append(f"{row['name']}: {where}, {state}{tools}")
    lines += [_left_on(row) for row in payload["models"]
              if not payload["running"] and row["gate_port"] is not None and row["model_answering"]]
    return "\n".join(lines)


def _left_on(row: dict) -> str:
    """The warning for a gated model up with no gate, with the command that gets it stopped."""
    if row["started_by_gate"]:
        return t("With the gate down nothing will stop {name}. To have it stopped after {minutes} idle minutes, "
                 "run: nexgen local gate start", name=row["name"], minutes=row["idle_minutes"])
    return t("With the gate down nothing will stop {name}, and the gate did not start it: stop it with "
             "nexgen local stop", name=row["name"])


def _entry_text(payload: dict) -> str:
    if payload["dry_run"]:
        return payload["script"]
    changed = t("written") if payload["changed"] else t("already as it should be")
    return t("{path}: {changed}", path=payload["path"], changed=changed)


def cmd_status(args: argparse.Namespace) -> int:
    return _run(args, gate.status, _status_text)


def cmd_start(args: argparse.Namespace) -> int:
    return _run(args, gate.start, lambda payload: t("The gate runs (pid {pid})", pid=payload["pid"]))


def cmd_stop(args: argparse.Namespace) -> int:
    return _run(args, gate.stop, lambda payload: t(
        "Gate stopped; models stopped: {names}", names=", ".join(payload["stopped"]) or t("none")))


def cmd_install(args: argparse.Namespace) -> int:
    return _run(args, lambda specs: gate_startup.install(args.dry_run), _entry_text)


def cmd_uninstall(args: argparse.Namespace) -> int:
    return _run(args, lambda specs: gate_startup.uninstall(args.dry_run), _entry_text)


def cmd_run(args: argparse.Namespace) -> int:
    try:
        specs = load_models()
    except ModelsConfigError as exc:
        print(exc.message, file=sys.stderr)
        return model_slot.EXIT_INVALID
    return gate.run(specs, service=args.service)


def register(sub: argparse._SubParsersAction) -> None:
    """The gate verb and its actions."""
    parser = sub.add_parser("gate", help=t("starts a local model on demand and stops it when idle"))
    actions = parser.add_subparsers(dest="gate_action", required=True)

    run = actions.add_parser("run", help=t("serve in this process until stopped (the logon entry runs it hidden)"))
    run.add_argument("--service", action="store_true", help=argparse.SUPPRESS)
    run.set_defaults(func=cmd_run)

    status = actions.add_parser("status", help=t("show whether the gate runs and what it holds (read-only)"))
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    start = actions.add_parser("start", help=t("start the gate hidden, and wait until it answers"))
    start.add_argument("--json", action="store_true")
    start.set_defaults(func=cmd_start)

    stop = actions.add_parser("stop", help=t("stop the gate and the models it started"))
    stop.add_argument("--json", action="store_true")
    stop.set_defaults(func=cmd_stop)

    for name, handler, said in (
        ("install", cmd_install, t("put the hidden gate entry in the Startup folder")),
        ("uninstall", cmd_uninstall, t("take the gate's Startup entry away")),
    ):
        action = actions.add_parser(name, help=said)
        action.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
        action.add_argument("--json", action="store_true")
        action.set_defaults(func=handler)
