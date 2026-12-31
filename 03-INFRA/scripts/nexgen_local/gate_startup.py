"""The logon entry of the local model gate: one hidden VBS in the Startup folder.

One job: put the gate in the Startup folder so it is there after a sign-in, hidden and
at low priority, and take it away again. It replaces only a file it wrote itself: a
script of the person's with another name is left where it is and named. Nothing here
starts the gate now; `nexgen local gate start` does that.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.processes import vbs_literal

from . import gate_resume
from .model_slot import Outcome
from .model_slot import EXIT_FAILED, EXIT_INVALID, EXIT_OK

#: The Startup entry, its first line the mark that says the file is ours.
STARTUP_NAME = "NeXgen Local Gate.vbs"
STARTUP_MARK = "' NeXgen local gate: starts the local model gate hidden at logon"


class GateStartupError(Exception):
    """There is nowhere to write the logon entry."""


def startup_path() -> Path:
    """The Startup entry of this computer; `GateStartupError` when APPDATA is not set."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise GateStartupError(t("APPDATA is not set: there is no Startup folder to write"))
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / STARTUP_NAME


def launcher() -> str:
    """The `nexgen` command the logon entry runs: the one installed here, else the one on PATH."""
    local = resolve_home() / ".local" / "bin" / ("nexgen.cmd" if os.name == "nt" else "nexgen")
    if local.is_file():
        return str(local)
    return shutil.which("nexgen") or "nexgen"


def startup_script(command: str) -> str:
    """The VBS Windows runs at logon: the gate, hidden, at the priority it lowers itself to."""
    return "\r\n".join([
        STARTUP_MARK,
        'Set shell = CreateObject("WScript.Shell")',
        f'shell.Run "cmd /d /c call ""{vbs_literal(command)}"" local gate run --service", 0, False',
        "",
    ])


def _ours(path: Path) -> bool:
    try:
        with path.open(encoding="utf-8", errors="replace", newline="") as handle:
            return handle.read(len(STARTUP_MARK) + 1).startswith(STARTUP_MARK)
    except OSError:  # nexgen: allow reason="a file that cannot be read cannot be proved ours: it stays"
        return False


def _current(path: Path) -> str:
    """What the entry holds now, read without newline translation so it compares with what would be written."""
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def install(dry_run: bool = False) -> Outcome:
    """Put the hidden logon entry in the Startup folder, replacing only a previous one of ours."""
    if os.name != "nt":
        return Outcome.failure(EXIT_INVALID, "windows_only",
                               t("The logon entry is Windows-only: start the gate with `nexgen local gate start`"))
    try:
        path = startup_path()
    except GateStartupError as exc:
        return Outcome.failure(EXIT_INVALID, "no_startup_folder", str(exc))
    script = startup_script(launcher())
    if path.exists() and not _ours(path):
        return Outcome.failure(EXIT_INVALID, "startup_entry_foreign",
                               t("{path} is not the gate's entry: move it away first", path=path))
    current = ""
    if path.exists():
        try:
            current = _current(path)
        except OSError as exc:  # nexgen: allow reason="an entry that cannot be read cannot be compared: it is left and the failure is named"
            return Outcome.failure(EXIT_FAILED, "startup_entry_unreadable",
                                   t("{path} cannot be read: {error}", path=path, error=exc))
    changed = current != script
    if changed and not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, script, newline="")
    return Outcome(EXIT_OK, {"ok": True, "path": str(path), "changed": changed, "dry_run": dry_run,
                             "script": script if dry_run else ""})


def uninstall(dry_run: bool = False) -> Outcome:
    """Take the gate's logon entry away; a file that is not ours is left and named."""
    if os.name != "nt":
        return Outcome.failure(EXIT_INVALID, "windows_only", t("The logon entry is Windows-only"))
    try:
        path = startup_path()
    except GateStartupError as exc:
        return Outcome.failure(EXIT_INVALID, "no_startup_folder", str(exc))
    if not dry_run:
        gate_resume.discard()
    if not path.exists():
        return Outcome(EXIT_OK, {"ok": True, "path": str(path), "changed": False, "dry_run": dry_run})
    if not _ours(path):
        return Outcome.failure(EXIT_INVALID, "startup_entry_foreign",
                               t("{path} is not the gate's entry: it was left as it is", path=path))
    if not dry_run:
        path.unlink()
    return Outcome(EXIT_OK, {"ok": True, "path": str(path), "changed": True, "dry_run": dry_run})
