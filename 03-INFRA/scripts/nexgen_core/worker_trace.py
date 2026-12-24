#!/usr/bin/env python3
"""What an Orca worker leaves behind goes with it, without anything left running to watch for it.

nexgen: one-job reason="mark a worker at birth and, once its work is delivered and its terminal released, close its programs and remove its folder"
One job: a worker is known by `ORCA_TERMINAL_HANDLE`, which everything it starts inherits. At birth it gets
a folder of its own under `<temp>/nexgen/`; after delivery the processes that carry its handle are closed and
the folder goes. A turn that ends is not a delivery: only Orca's `worker-list` says that. What cannot be read
is left alone and logged. Started by the CLI hooks (`nexgen-worker.mjs`), never on a clock.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nexgen_core import clean_keep, leftover_programs, orphan_helpers, process_table, processes  # noqa: E402 - script entry
from nexgen_core.files import atomic_write_text  # noqa: E402
from nexgen_core.folder_users import Unreadable  # noqa: E402
from nexgen_core.orca_finished import FINAL_STATES  # noqa: E402
from nexgen_core.orca_workspaces import _call  # noqa: E402
from nexgen_core.paths import resolve_state_dir  # noqa: E402

HANDLE = "ORCA_TERMINAL_HANDLE"
CARD = ".nexgen-card.json"
#: How long after delivery the terminal may stay open before nothing is touched, and how often Orca is asked.
RELEASE_WAIT_SECONDS, ASK_EVERY_SECONDS, GENTLE_SECONDS = 600, 30, 3
REPORT_DAYS, UNLISTED_SECONDS = 7, 86400


def root() -> Path:
    return Path(tempfile.gettempdir()) / "nexgen"


def card_of(folder: Path) -> dict:
    try:
        found = json.loads((folder / CARD).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="a folder without a readable card says nothing about itself"
        return {}
    return found if isinstance(found, dict) else {}


def kept(card: dict) -> bool:
    return str(card.get("until") or "") >= date.today().isoformat()


def say(line: str) -> None:
    """One line in the log the doctor's reader can open."""
    log = resolve_state_dir() / "worker-trace.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        out.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")


def states() -> dict[str, tuple[str, str, str]] | None:
    """By handle: (worker state, terminal state, run) of its newest dispatch; None when Orca cannot say."""
    from nexgen_core.checks.orca_checks import _binary  # here: the doctor's module imports this one

    binary = _binary()
    ok, result, _said = _call(binary, "orchestration", "worker-list", "--full", "--limit", "100") if binary else (False, {}, "")
    if not ok:
        return None
    found: dict[str, tuple[str, str, str]] = {}
    for row in result.get("workers") or []:
        found.setdefault(str(row.get("agentTerminalHandle")),
                         (str(row.get("workerState")), str(row.get("terminalState")), str(row.get("runId") or "")))
    return found


def state_of(handle: str) -> tuple[str, str, str] | None:
    return (states() or {}).get(handle)


def named(handle: str, run: str) -> bool:
    """Whether a message of the worker's run points inside its folder; unreadable counts as yes."""
    from nexgen_core.checks.orca_checks import _binary

    binary = _binary()
    ok, result, _said = _call(binary, "orchestration", "inbox", "--run", run, "--full", "--limit", "500") if binary else (False, {}, "")
    said = re.sub(r"[\\/]+", "/", json.dumps(result.get("messages") or []))  # JSON doubles backslashes
    return not ok or f"nexgen/{handle}".casefold() in said.casefold()


def programs_of(handle: str, born: float) -> tuple[list[process_table.Entry], int]:
    """The processes that carry this worker's handle and may be closed, and how many could not be read."""
    keep, found, unread = clean_keep.load(), [], 0
    for entry in process_table.running():
        # a console's own host ends with its program; ending it would end a protected one
        if not entry.mine or entry.pid == os.getpid() or entry.name.casefold() == "conhost.exe" or (entry.created or born) < born - 1:
            continue
        environment = process_table.environment(entry.pid)
        if environment is None:
            unread += 1
        elif environment.get(HANDLE) == handle and not leftover_programs._protected([entry], {}, keep, places=False):
            found.append(entry)
    return found, unread


def close(entries: list[process_table.Entry]) -> list[process_table.Entry]:
    """Ask, then force; a number that meanwhile became another process is never signalled. Returns survivors."""
    mine = {(e.pid, e.created) for e in entries}
    for force in (False, True):
        alive = [e for e in process_table.running() if (e.pid, e.created) in mine]
        for entry in alive:
            try:
                orphan_helpers.signal_process(entry.pid, force)
            except OSError:  # nexgen: allow reason="it ended meanwhile, or it is reported as a survivor below"
                continue
        if alive:
            time.sleep(GENTLE_SECONDS)
    return [e for e in process_table.running() if (e.pid, e.created) in mine]


def _writable_again(function, path, error) -> None:
    """A read-only entry: only the two calls that take a path alone are tried again, never through a link."""
    if function not in (os.unlink, os.rmdir) or os.path.islink(path):
        raise error if isinstance(error, BaseException) else error[1]
    os.chmod(path, os.stat(path).st_mode | stat.S_IWUSR)
    function(path)


def remove(folder: Path, tries: int = 3) -> bool:
    """The folder goes, with a few tries for a file another program still holds. Links are not followed."""
    for attempt in range(tries):
        try:
            shutil.rmtree(folder, **({"onexc": _writable_again} if sys.version_info >= (3, 12)
                                     else {"onerror": _writable_again}))
        except FileNotFoundError:  # nexgen: allow reason="gone is what was wanted"
            return True
        except OSError:  # nexgen: allow reason="retried, then reported by the caller's log line"
            time.sleep(attempt + 1)
        else:
            return True
    return False


def finish(handle: str, run: str = "") -> None:
    """Close this worker's programs and remove its folder, unless its delivery points into it."""
    folder = root() / handle
    card = card_of(folder)
    programs, unread = programs_of(handle, float(card.get("born") or 0))
    left = close(programs)
    if folder.exists() and run and not card.get("until") and named(handle, run):
        card["until"] = (date.today() + timedelta(days=REPORT_DAYS)).isoformat()
        atomic_write_text(folder / CARD, json.dumps(card))
    gone = not folder.exists() or (not kept(card) and remove(folder))
    say(f"{handle}: closed {len(programs) - len(left)}, still running {len(left)}, unreadable {unread}, "
        f"folder {'removed' if gone else 'kept until ' + card['until'] if kept(card) else 'NOT removed'}")


def delivered(handle: str, sleep=time.sleep) -> None:
    """At a turn's end: nothing unless Orca says the work is over; then wait for the release and finish."""
    state = state_of(handle)
    if state is None or state[0] not in FINAL_STATES:
        return
    for _ in range(RELEASE_WAIT_SECONDS // ASK_EVERY_SECONDS):
        if state[1] == "released":
            finish(handle, state[2])
            return
        sleep(ASK_EVERY_SECONDS)
        state = state_of(handle)
        if state is None or state[0] not in FINAL_STATES:
            return
    say(f"{handle}: delivered, its terminal is still open: nothing touched")


def _owner() -> process_table.Entry | None:
    """The agent CLI this hook runs under."""
    by_pid = {e.pid: e for e in process_table.running()}
    at, seen = by_pid.get(os.getpid()), set()
    while at is not None and at.pid not in seen:
        if orphan_helpers._owns_a_session(at):
            return at
        seen.add(at.pid)
        at = by_pid.get(at.ppid)
    return None


def sweep_dead(own: str) -> None:
    """Workers that ended abruptly: only the cards under `nexgen/`, and Orca is asked once for all."""
    alive = {(e.pid, e.created) for e in process_table.running()}
    suspects = [(folder, card) for folder in root().glob("structworker_*")
                if folder.name != own and not kept(card := card_of(folder))
                and (card.get("owner"), card.get("owner_started")) not in alive]
    listed = states() if suspects else None
    if listed is None:
        return
    for folder, card in suspects:
        state = listed.get(folder.name)
        if state is None:  # older than the newest hundred: over once it has been still for a day
            over = time.time() - folder.stat().st_mtime > UNLISTED_SECONDS
        else:
            # after a restart many are `ready` with a dead program and are resumed: only a final state ends one
            over = state[0] in FINAL_STATES and (bool(card.get("owner")) or state[1] == "released")
        if over:
            finish(folder.name, state[2] if state else "")


def birth(handle: str) -> None:
    """The worker's folder and card; its commands' temporary files go there where the CLI allows it."""
    folder = root() / handle
    folder.mkdir(parents=True, exist_ok=True)
    owner = _owner()
    card = {**card_of(folder), "handle": handle, "born": owner.created if owner else 0,
            "owner": owner.pid if owner else 0, "owner_started": owner.created if owner else 0}
    atomic_write_text(folder / CARD, json.dumps(card))
    if owner:
        processes.lower_priority(owner.pid)  # once: what it starts inherits it
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if env_file:
        quoted = folder.as_posix().replace("'", "'\\''")
        with open(env_file, "a", encoding="utf-8", newline="\n") as out:
            out.writelines(f"export {name}='{quoted}'\n" for name in ("TMP", "TEMP", "TMPDIR"))


def stale() -> list[str]:
    """The folders that should have gone: their worker's program is gone, or their date has passed."""
    folders = list(root().glob("structworker_*"))
    if not folders:
        return []
    alive = {(e.pid, e.created) for e in process_table.running()}
    today = date.today().isoformat()
    found = []
    for folder in folders:
        card = card_of(folder)
        dead = bool(card.get("owner")) and (card["owner"], card.get("owner_started")) not in alive
        expired = bool(card.get("until")) and str(card["until"]) < today
        if expired or (dead and not kept(card)):
            found.append(str(folder))
    return found


def main(argv: list[str]) -> int:
    handle = argv[2] if len(argv) > 2 else os.environ.get(HANDLE, "")
    if not handle.startswith("structworker_") or Path(handle).name != handle:
        return 0
    try:
        {"birth": birth, "sweep": sweep_dead, "delivered": delivered}[argv[1]](handle)
    except (OSError, Unreadable) as exc:
        say(f"{handle}: nothing touched: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
