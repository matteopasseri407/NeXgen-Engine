"""Runs one command of an update, with a time limit, and stops it for good when the limit passes.

One job: start a program, wait for it at most `timeout` seconds, and leave no process of its behind when it is
cut short. `updater._run` picks the limit and calls this; it stays the name tests and callers use.
"""
from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from nexgen_core import git_ops_state, update_channel, updater_steps
from nexgen_core.i18n import t
from nexgen_core.lock import EXIT_BUSY_MANUAL
from nexgen_core.processes import force_stop_process_tree
from nexgen_core.updater_errors import StepTimeout, UpdateError


#: Seconds to wait before running again a step another alignment of this machine kept from the host lock.
LOCK_BUSY_RETRY_SECONDS = (10.0,) * 6


def _launch(args: Sequence[str], cwd: Path, capture: bool, no_window: dict[str, Any]) -> subprocess.Popen:
    env = {**os.environ, **update_channel.NONINTERACTIVE_ENV, git_ops_state.DURING_UPDATE_ENV: "1"}
    if args and args[0] == "git":
        if os.name == "nt":  # its own console, never shown: closing the terminal does not stop it half way
            no_window = {**no_window, "creationflags": subprocess.CREATE_NO_WINDOW}
        env["LANGUAGE"] = "en"  # git's own messages are matched below ("unable to unlink"), whatever the person's language
    try:
        return subprocess.Popen(
            list(args), cwd=str(cwd), text=True, encoding="utf-8", errors="replace",
            # Nobody types into an update: a child that asks (a passphrase, a password) sees the end of
            # input and fails, instead of holding the terminal until its time limit.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if capture else updater_steps.child_stdout(),
            stderr=subprocess.PIPE if capture else None,
            start_new_session=os.name == "posix",
            env=env,
            # Without these, a console child of a parent that has no console (the
            # hourly heartbeat) opens a window on every git call of an update.
            **no_window,
        )
    except OSError as exc:
        raise UpdateError(f"cannot launch update command ({type(exc).__name__})") from exc


def _wait(proc: subprocess.Popen, timeout: float, group: int | None) -> tuple[str | None, str | None, int | None]:
    """The output of a command that finished in time; a timeout stops its whole tree and raises `StepTimeout`.

    The last value is the process group still to be stopped: None once the tree is known to be gone.
    """
    try:
        out, err = proc.communicate(timeout=timeout)
        return out, err, None
    except subprocess.TimeoutExpired as exc:
        stopped = force_stop_process_tree(proc, process_group=group)
        if stopped:
            group = None
        try:
            proc.communicate(timeout=1)
        except subprocess.TimeoutExpired:
            stopped = False
        suffix = "" if stopped else "; process cleanup not confirmed"
        raise StepTimeout(
            f"update command timeout after {timeout:g}s{suffix}; outcome may be unknown", waited=timeout,
        ) from exc


def run_command(
    args: Sequence[str], *, cwd: Path, check: bool, capture: bool, timeout: float, no_window: dict[str, Any],
) -> subprocess.CompletedProcess[str]:
    proc = _launch(args, cwd, capture, no_window)
    group = proc.pid if os.name == "posix" else None
    # Success leaves grandchildren alone: killing the process group after a
    # successful communicate() risks SIGKILL on a reused PGID, and would take
    # down legitimately daemonized helpers. Only a still-running child (poll
    # is None: timeout, interrupt) is stopped via force_stop_process_tree.
    try:
        out, err, group = _wait(proc, timeout, group)
        result = subprocess.CompletedProcess(list(args), proc.returncode, out, err)
    except OSError as exc:
        raise UpdateError(f"update command I/O failed ({type(exc).__name__})") from exc
    except BaseException:  # interrupted updater must not leave its command running
        force_stop_process_tree(proc, process_group=group)
        raise
    finally:
        if proc.poll() is None:
            force_stop_process_tree(proc, process_group=group)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "command failed").strip()
        raise UpdateError(f"{' '.join(args)}: {detail}")
    return result


def run_when_free(u, args: Sequence[str], *, cwd: Path, capture: bool) -> subprocess.CompletedProcess[str]:
    """A command that takes the host lock, run again while another alignment of this machine holds it.

    It gave up after its own wait with the "busy" exit code and changed nothing, so running it again is safe.
    """
    result = u._run(args, cwd=cwd, check=False, capture=capture)
    for wait in LOCK_BUSY_RETRY_SECONDS:
        if result.returncode != EXIT_BUSY_MANUAL:
            break
        print(t("Another alignment is running on this machine; trying again in {seconds}s...", seconds=f"{wait:g}"), flush=True)
        time.sleep(wait)
        result = u._run(args, cwd=cwd, check=False, capture=capture)
    return result
