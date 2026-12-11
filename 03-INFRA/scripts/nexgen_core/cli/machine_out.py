"""One answer shape for a machine: a single JSON object, and the same object on failure.

One job: print what a command did as one JSON object on stdout, keep every other line off stdout, and turn a
failure into `{"ok": false, "error": ..., "remedy": ...}` with a non-zero code. A bot in a chat reads this
instead of parsing sentences, so the shape does not change from one command to the next.
"""
from __future__ import annotations

import contextlib
import io
import json
from collections.abc import Callable

from nexgen_core.i18n import t


def add_write_options(parser) -> None:
    """Let a writing command preview its work and answer as one object."""
    parser.add_argument("--dry-run", action="store_true", help=t("Show what would change, write nothing"))
    parser.add_argument("--json", action="store_true", help=t("Machine-readable output"))


def emit(payload: dict) -> None:
    """Print one JSON object with encoding-independent ASCII escapes."""
    print(json.dumps(payload, indent=2, ensure_ascii=True))


def failure(error: str, remedy: str, **extra) -> dict:
    """The object a failed command prints: what went wrong and the command that fixes it."""
    return {"ok": False, "changed": False, "error": error, "remedy": remedy, **extra}


def run_quietly(fn: Callable[[], int]) -> tuple[int, str, str]:
    """Run a command that prints, keeping its output off stdout; returns (code, stdout text, stderr text)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn()
    return code, out.getvalue(), err.getvalue()


def first_line(*texts: str) -> str:
    """The first non-empty line of the given texts, for the `error` field."""
    for text in texts:
        for line in text.splitlines():
            if line.strip():
                return line.strip()
    return ""


def finish(code: int, payload: dict, *, error: str = "", remedy: str = "") -> int:
    """Print `payload` (or the failure object when `code` is not 0) and return `code`."""
    if code == 0:
        emit({"ok": True, **payload})
    else:
        emit(failure(error or payload.get("message", ""), remedy, **{k: v for k, v in payload.items() if k != "message"}))
    return code
