"""`nexgen local add|remove|list`: the verbs over the machine's declaration of models.

One job: turn the command line into one model of `local-models.yaml` (or take one out, or show them
all). Nothing here starts or stops a model; `list` does not even ask whether one answers. The CLIs
learn about a new model at the next `nexgen sync`, which these verbs say.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from nexgen_core.i18n import t

from .. import llama_cpp, model_slot, models_edit, preflight, strata_engine, unsloth_engine
from ..model_slot import Outcome
from ..models_config import NAME, OWN_PROGRAMS, ModelsConfigError, ModelSpec, load_models, models_file
from ..presets import PRESETS
from .models import emit

FIRST_PORT = 8080


def _declared(path: Path) -> list[ModelSpec]:
    return load_models(path) if path.is_file() else []


def _refuse(error: str, message: str) -> Outcome:
    return Outcome.failure(model_slot.EXIT_INVALID, error, message)


def _free_port(specs: list[ModelSpec]) -> int:
    """The first port from 8080 that no declared model uses and nothing listens on now."""
    taken = {spec.port for spec in specs}
    port = FIRST_PORT
    while port in taken or preflight.listening(port):
        port += 1
    return port


def _wrong(args: argparse.Namespace, specs: list[ModelSpec]) -> Outcome | None:
    """Why this model cannot be declared, before anything is written."""
    if not NAME.match(args.name):
        return _refuse("invalid_name", t("A model name is made of letters, digits, dots, dashes or underscores"))
    if any(spec.name == args.name for spec in specs):
        return _refuse("already_declared", t("Model '{name}' is declared already", name=args.name))
    if args.engine == llama_cpp.ENGINE:
        if not args.model or not Path(args.model).expanduser().is_file():
            return _refuse("model_file_missing",
                           t("{name}: the model file {path} does not exist", name=args.name, path=args.model or "--model"))
    if args.engine in OWN_PROGRAMS and any((args.ctx, args.gpu_layers, args.preset, args.arg)):
        return _refuse("invalid_value", t("--ctx, --gpu-layers, --preset and --arg are llama.cpp's: {engine} runs with the "
                                          "settings saved in its own program", engine=args.engine))
    if args.preset and args.preset not in PRESETS:
        return _refuse("unknown_preset", t("Unknown preset '{name}'; presets: {known}", name=args.preset, known=", ".join(PRESETS)))
    return None


def _row(args: argparse.Namespace, specs: list[ModelSpec]) -> dict:
    """The entry to write: only what was asked, plus the port and the preset's sampling values."""
    row: dict = {"name": args.name, "engine": args.engine}
    if args.engine in OWN_PROGRAMS:
        asked = {"profile": args.profile, "model": args.model, "api_key_env": args.api_key_env, "port": args.port}
    else:
        row["model"] = Path(args.model).expanduser().resolve().as_posix()
        row["port"] = args.port if args.port is not None else _free_port(specs)
        asked = {}
    optional = {**asked, "program": args.program, "ctx": args.ctx, "gpu_layers": args.gpu_layers,
                "vram_gb": args.vram_gb, "args": args.arg}
    row.update({key: value for key, value in optional.items() if value not in (None, "", [])})
    if args.preset:
        row["preset"] = args.preset
        row["sampling"] = dict(PRESETS[args.preset][1])
    return row


def _add(args: argparse.Namespace) -> Outcome:
    path = models_file()
    specs = _declared(path)
    refusal = _wrong(args, specs)
    if refusal is not None:
        return refusal
    row = _row(args, specs)
    try:
        OWN_PROGRAMS.get(args.engine, llama_cpp).fields(row)
    except ValueError as exc:
        return _refuse("invalid_value", str(exc))
    text = models_edit.appended(path.read_text(encoding="utf-8") if path.is_file() else "", row)
    if not args.dry_run:
        models_edit.save(path, text, [spec.name for spec in specs] + [args.name])
    program = row.get("program", OWN_PROGRAMS.get(args.engine, llama_cpp).DEFAULT_PROGRAM)
    return Outcome(model_slot.EXIT_OK, {
        "ok": True, "changed": not args.dry_run, "dry_run": args.dry_run, "model": row, "file": str(path),
        "program_found": shutil.which(program) is not None,
        "preset_source": PRESETS[args.preset][0] if args.preset else "", "next": "nexgen sync",
    })


def _remove(args: argparse.Namespace) -> Outcome:
    path = models_file()
    specs = load_models(path)
    names = [spec.name for spec in specs]
    if args.name not in names:
        return _refuse("unknown_model", t("Unknown model '{name}'; declared: {known}", name=args.name, known=", ".join(names)))
    if model_slot.probe(specs[names.index(args.name)]):
        return _refuse("model_running", t("{name} is running: stop it before taking it out", name=args.name))
    text = models_edit.without(path.read_text(encoding="utf-8"), names.index(args.name))
    if not args.dry_run:
        models_edit.save(path, text, [name for name in names if name != args.name])
    return Outcome(model_slot.EXIT_OK, {
        "ok": True, "changed": not args.dry_run, "dry_run": args.dry_run, "model": args.name, "file": str(path),
        "next": "nexgen sync",
    })


def _list(args: argparse.Namespace) -> Outcome:
    path = models_file()
    rows = [{"name": s.name, "engine": s.engine or "own commands", "port": s.port, "model": s.model_file,
             "ctx": s.ctx, "gpu_layers": s.gpu_layers, "vram_gb": s.vram_gb, "preset": s.preset,
             "opencode_model": s.opencode_model, "note": s.note, "ctx_source": s.ctx_source,
             "source_problem": s.source_problem, "gate_port": s.gate.port if s.gate else None,
             "idle_minutes": s.gate.idle_minutes if s.gate else None} for s in load_models(path)]
    return Outcome(model_slot.EXIT_OK, {"ok": True, "file": str(path), "models": rows})


def _text(payload: dict) -> str:
    if "models" in payload:
        lines = []
        for row in payload["models"]:
            line = f"{row['name']}: {row['engine']}, port {row['port']}"
            if row.get("gate_port"):
                line += t(", gate on {port}", port=row["gate_port"])
            if row["ctx_source"]:
                line += t(", context {ctx} from {source}", ctx=row["ctx"], source=row["ctx_source"])
            lines.append(line + (f". {row['source_problem']}" if row["source_problem"] else ""))
        return "\n".join(lines) or t("No local models are declared.")
    name = payload["model"]["name"] if isinstance(payload["model"], dict) else payload["model"]
    if payload["dry_run"]:
        return t("Dry run: {path} would change for {name}", path=payload["file"], name=name)
    return t("{path} updated for {name}. Run `nexgen sync` to bring it into the CLIs.", path=payload["file"], name=name)


def _command(act) -> int:
    def run(args: argparse.Namespace) -> int:
        try:
            outcome = act(args)
        except ModelsConfigError as exc:
            outcome = _refuse(exc.code, exc.message)
        return emit(args, outcome, _text)

    return run


def _writes(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    parser.add_argument("--json", action="store_true")


def register(sub: argparse._SubParsersAction) -> None:
    """The three verbs and their options."""
    add = sub.add_parser("add", help=t("declare a model served by llama.cpp, Strata or Unsloth on this machine"))
    add.add_argument("name")
    add.add_argument("--engine", choices=(llama_cpp.ENGINE, strata_engine.ENGINE, unsloth_engine.ENGINE), default=llama_cpp.ENGINE,
                     help=t("who serves the model (default llama.cpp)"))
    add.add_argument("--model", help=t("llama.cpp: the GGUF file; Unsloth: repo:QUANT as Studio lists it; Strata: leave out"))
    add.add_argument("--profile", help=t("Strata: the saved profile to start (`strata profile list`)"))
    add.add_argument("--port", type=int, help=t("port on 127.0.0.1 (llama.cpp: the first free from 8080; Strata: the profile's; Unsloth: 8888)"))
    add.add_argument("--ctx", type=int, help=t("context size in tokens"))
    add.add_argument("--gpu-layers", dest="gpu_layers", type=int, help=t("layers kept on the video card"))
    add.add_argument("--api-key-env", dest="api_key_env", help=t("Strata, Unsloth: NAME of the variable holding the server's key"))
    add.add_argument("--vram-gb", dest="vram_gb", type=float, help=t("video memory the model takes, in GB"))
    add.add_argument("--preset", help=t("sampling values of a model family: {known}", known=", ".join(PRESETS)))
    add.add_argument("--program", help=t("llama-server, strata or unsloth to run (default: the one on PATH)"))
    add.add_argument("--arg", action="append", help=t("one more argument for llama-server (repeatable: --arg=--flag)"))
    _writes(add)
    add.set_defaults(func=_command(_add))

    remove = sub.add_parser("remove", help=t("take a model out of the declaration (the file stays)"))
    remove.add_argument("name")
    _writes(remove)
    remove.set_defaults(func=_command(_remove))

    listing = sub.add_parser("list", help=t("show the declared models (starts and asks nothing)"))
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=_command(_list))
