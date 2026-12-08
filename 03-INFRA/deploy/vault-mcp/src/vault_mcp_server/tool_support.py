"""What every tool function shares: its note reference and a failure the model can read.

One job: turn what a caller passed, and what the vault raised, into the form the MCP runtime answers with.
Why it exists: the read tools (server.py) and the write tools (write_tools.py) must refuse the same way.
"""
from __future__ import annotations

import functools
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from .note_ref import resolve_note_ref


def _note_ref_for_tool(**given: str | None) -> str:
    """The reference the caller meant, or a `ToolError` the model can read and act on.

    `resolve_note_ref` raises `ValueError` so it stays testable without the
    MCP runtime, but the SDK answers any other exception with a bare
    "Error executing tool <name>": the diagnostic reaches the model only as
    the SDK's `ToolError`.
    """
    try:
        return resolve_note_ref(**given)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def _tool_errors(tool):
    """Answer a vault failure as a `ToolError` the model can read and act on.

    Every message `vault.py` raises already carries the reason and the next
    step, and it must stay free of the MCP runtime to be testable on its own.
    The SDK turns any other exception into the bare "Error executing tool
    <name>", so without this wrapper the model reads a failure it cannot
    diagnose and pays for a blind retry; a `ToolError`'s text is what it
    gets instead.
    """

    @functools.wraps(tool)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return tool(*args, **kwargs)
        except ToolError:
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            raise ToolError(str(exc)) from exc

    return wrapper
