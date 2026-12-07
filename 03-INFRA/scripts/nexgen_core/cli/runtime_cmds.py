"""Check or provision the engine's Python runtime for people and machines."""
from __future__ import annotations

import sys

from nexgen_core import runtime
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.paths import installed_as_package, resolve_engine_root, resolve_runtime_dir


def _check(args) -> int:
    """Check the current interpreter and explain missing dependencies."""
    missing = runtime.missing_imports()
    message = (t("Missing: {names}", names=", ".join(runtime.ESSENTIAL_IMPORTS[m] for m in missing)) if missing
               else t("Every essential library can be imported."))
    if getattr(args, "json", False):
        machine_out.emit({"ok": not missing, "changed": False, "missing": missing, "message": message})
    else:
        print(message)
    return 1 if missing else 0


def cmd_runtime(args) -> int:
    """Check or provision the environment, with a read-only preview."""
    if args.runtime_action == "check":
        return _check(args)
    if installed_as_package():
        if not getattr(args, "json", False):
            print(t("This engine is installed as a package: its own environment is the runtime."))
        return _check(args)
    if getattr(args, "dry_run", False):
        payload = {"ok": True, "changed": False, "dry_run": True, "runtime": str(resolve_runtime_dir())}
        if getattr(args, "json", False):
            machine_out.emit(payload)
        else:
            print(t("Would check or provision the engine runtime at {path}", path=payload["runtime"]))
        return 0
    try:
        if getattr(args, "json", False):
            result = runtime.ensure_runtime(resolve_runtime_dir(), resolve_engine_root().parent, log=lambda _: None)
        else:
            result = runtime.ensure_runtime(resolve_runtime_dir(), resolve_engine_root().parent)
    except runtime.RuntimeProvisionError as exc:
        if getattr(args, "json", False):
            machine_out.emit(machine_out.failure(str(exc), t("Check the runtime and retry.")))
        else:
            print(f"nexgen runtime: {exc}", file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        machine_out.emit({"ok": True, "changed": result.changed, "detail": result.detail})
    else:
        print(t("Engine environment: {detail}.", detail=result.detail))
    return 0
