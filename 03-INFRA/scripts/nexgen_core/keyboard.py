"""The one way the engine asks a person something: is there a real keyboard, and the question.

A bot starts the engine with stdin closed. On Linux that stream says it is not a terminal; on Windows the
NUL device says it is one, and a hidden prompt then reads the console and waits for a key that never
comes. Every question goes through here, so "nobody can type" is one answer everywhere: `EOFError`.

Standard library only: the installer asks before the engine's environment exists.
"""
from __future__ import annotations

import getpass
import os
import sys


def present() -> bool:
    """Whether a person can type an answer on this process's input."""
    stream = sys.stdin
    if stream is None or not stream.isatty():
        return False
    if os.name != "nt":
        return True
    try:
        descriptor = stream.fileno()
    except (AttributeError, OSError, ValueError):  # nexgen: allow reason="a stand-in stream has no descriptor to question: its own answer stands"
        return True
    return _is_console(descriptor)


def _is_console(descriptor: int) -> bool:
    """Windows only: a console answers GetConsoleMode, the NUL device does not."""
    import ctypes
    import msvcrt

    try:
        handle = msvcrt.get_osfhandle(descriptor)
    except OSError:  # nexgen: allow reason="a closed descriptor is no keyboard"
        return False
    mode = ctypes.c_ulong()
    return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)))


def ask(prompt: str = "") -> str:
    """`input()` for a person who is there; `EOFError` when there is no keyboard."""
    if not present():
        raise EOFError("no keyboard")
    return input(prompt)


def ask_hidden(prompt: str) -> str:
    """`getpass()` for a person who is there; `EOFError` when there is no keyboard."""
    if not present():
        raise EOFError("no keyboard")
    return getpass.getpass(prompt)
