"""No test opens a window, and no test reaches the real Task Scheduler.

Loaded by `conftest.py`. On Windows every child the test process starts gets a hidden
console unless it can share the one pytest is on: a detached or new-console launch is
turned into `CREATE_NO_WINDOW`, because its own children would open visible windows.
`schtasks.exe` is refused: a test that forgot to replace it was deleting the machine's
own tasks.
"""
from __future__ import annotations

import os
import subprocess

NO_WINDOW, DETACHED, NEW_CONSOLE = 0x08000000, 0x00000008, 0x00000010


def hidden_flags(flags: int, has_console: bool) -> int:
    """The creation flags a test's child really starts with."""
    if flags & (DETACHED | NEW_CONSOLE):
        return (flags & ~(DETACHED | NEW_CONSOLE)) | NO_WINDOW
    return flags if has_console else flags | NO_WINDOW


def is_task_scheduler(args) -> bool:
    """Whether this command line starts `schtasks`."""
    first = args if isinstance(args, str) else (list(args) or [""])[0]
    name = str(first).replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.split(" ")[0] in ("schtasks", "schtasks.exe")


def install() -> None:
    """Wraps `Popen` once, on Windows only."""
    if os.name != "nt" or getattr(subprocess.Popen, "_nexgen_hidden", False):
        return
    import ctypes

    original = subprocess.Popen.__init__

    def start(self, args, *rest, **kwargs):
        if is_task_scheduler(args):
            raise PermissionError("tests never reach the real Task Scheduler: replace the call")
        kwargs["creationflags"] = hidden_flags(
            kwargs.get("creationflags", 0) or 0, bool(ctypes.windll.kernel32.GetConsoleWindow()))
        original(self, args, *rest, **kwargs)

    subprocess.Popen.__init__ = start
    subprocess.Popen._nexgen_hidden = True
