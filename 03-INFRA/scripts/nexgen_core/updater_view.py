"""A live view of the `updater` module for the code that was moved out of it.

One job: let a moved function call `host._run(...)`, `host._git(...)` and the rest, and get whatever the `updater`
module holds at that moment. A test that replaces `updater._run` therefore still replaces it for every caller, and
the view works whichever way `updater.py` was loaded (as `nexgen_core.updater` or from its path).
"""
from __future__ import annotations

from typing import Any


class ModuleView:
    """Attribute reads go to the namespace the view was made from; nothing is copied."""

    def __init__(self, namespace: dict[str, Any]):
        self._namespace = namespace

    def __getattr__(self, name: str) -> Any:
        try:
            return self._namespace[name]
        except KeyError:
            raise AttributeError(name) from None
