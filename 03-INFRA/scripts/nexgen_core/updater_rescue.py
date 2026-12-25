"""A spare copy of the program, for the moment in which git rewrites the program itself.

One job: an update cut off while the folder moves leaves the engine made of pieces of two versions, and a program in
pieces cannot repair itself. So before the folder moves the whole program goes into a folder of the state directory,
removed when the engine is whole. The launchers (`shims.py`) start it when it is there: it puts the engine in order
and then runs the command the person typed. It holds the engine's `.py` files, in one archive, and nothing else.
The folder gets its name only when it is complete, so a copy cut short is never started.
"""
from __future__ import annotations

import os
import runpy
import shutil
import sys
import time
import zipfile
from pathlib import Path

from nexgen_core import updater_lock
from nexgen_core.i18n import t

FOLDER = "update-rescue"
ARCHIVE = "program.zip"
PROGRAM = Path(__file__).resolve().parent
START = f"import os, sys\nsys.path[0] = os.path.join(sys.path[0], {ARCHIVE!r})\nfrom nexgen_core.updater_rescue import main\nsys.exit(main())\n"
#: How long a command typed during an update waits for the folder to be whole.
WAIT_SECONDS = 60.0


def script(state_dir: Path) -> Path:
    """The file the launchers look for and start."""
    return state_dir / FOLDER / "__main__.py"


def leave(state_dir: Path) -> None:
    """Writes the spare copy. Called right before the folder moves; an error here stops the update with nothing moved."""
    unfinished = state_dir / f"{FOLDER}.part"
    for leftover in (unfinished, state_dir / FOLDER):
        if leftover.exists():
            shutil.rmtree(leftover)
    unfinished.mkdir(parents=True)
    with (unfinished / ARCHIVE).open("wb") as handle:
        with zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as copy:
            for path in sorted(PROGRAM.rglob("*.py")):
                copy.write(path, f"{PROGRAM.name}/{path.relative_to(PROGRAM).as_posix()}")
        _to_the_disk(handle)
    with (unfinished / script(state_dir).name).open("w", encoding="utf-8") as handle:
        handle.write(START)
        _to_the_disk(handle)
    os.replace(unfinished, state_dir / FOLDER)


def _to_the_disk(handle) -> None:
    """The power may go in the next second: that is the case this copy is for."""
    handle.flush()
    os.fsync(handle.fileno())


def forget(state_dir: Path) -> None:
    """Removes the spare copy: first what makes the launchers start it, then the rest."""
    script(state_dir).unlink(missing_ok=True)
    shutil.rmtree(state_dir / FOLDER, ignore_errors=True)


def repair(engine_repo: Path, state_dir: Path) -> None:
    """Puts the folder in order, once no update is at work in it, and removes the spare copy. Raises when it cannot."""
    from nexgen_core import updater, updater_deadlocks, updater_tree

    deadline = time.monotonic() + WAIT_SECONDS
    while script(state_dir).exists():
        try:
            with updater_lock.exclusive(state_dir, command="nexgen-update-rescue"):
                cut = updater_lock.read_journal(state_dir)
                updater._git(engine_repo, "rev-parse", "HEAD")
                target = str(cut.get("moving_to", ""))
                if target and updater._git(engine_repo, "cat-file", "-e", target, check=False).returncode:
                    return  # the update was moving another engine folder of this machine
                updater_deadlocks.clear(updater, engine_repo, float(cut.get("at", 0)))
                updater_tree.settle(updater, engine_repo, state_dir)
                forget(state_dir)
        except updater_lock.AlreadyRunning:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def main() -> int:
    """What the launcher starts: the repair, then the command as it was typed, from the engine's own folder."""
    spare, engine = Path(sys.argv[0]).resolve().parent, Path(os.environ["AGENT_ENGINE_ROOT"])
    if not os.environ.get("NEXGEN_DURING_UPDATE"):
        try:
            repair(engine.parent, spare.parent)
        except updater_lock.AlreadyRunning as busy:
            print(f"nexgen: {busy}", file=sys.stderr)
            return 1
        except Exception as exc:  # nexgen: allow reason="the last word before a broken program: any reason is said, in plain words"
            print(t(
                "nexgen: an update was cut off while it replaced the program, and the program could not be put back ({reason}). "
                "Your notes are safe. Close the programs that use NeXgen, or restart the computer, then run the same command again.",
                reason=(str(exc).splitlines() or [type(exc).__name__])[0],
            ), file=sys.stderr)
            return 1
    entry = engine / "scripts" / PROGRAM.name / "cli" / "__init__.py"
    # From here on the engine's own files answer, not the copy's.
    sys.path[:] = [place for place in sys.path if Path(place).resolve().parent != spare]
    for name in [name for name in sys.modules if name.split(".")[0] == PROGRAM.name]:
        del sys.modules[name]
    sys.argv[0] = str(entry)
    runpy.run_path(str(entry), run_name="__main__")
    return 0
