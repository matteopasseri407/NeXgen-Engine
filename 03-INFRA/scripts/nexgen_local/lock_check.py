"""What `nexgen local status` says about a model that runs outside the one-at-a-time lock.

One job: name the models that answer without being held by `nexgen local use`. Only `use` takes the lock; a model
started by hand, or one whose use has expired, answers with no record behind it and the card may then hold two. The
programs of the models are not touched: this only reads what answers and what is marked in use, and puts the remedy
in the message, so a bot that reads `status --json` finds the field and the fix in one place.
"""
from __future__ import annotations

from nexgen_core.i18n import t


def outside_the_lock(responding: list[str], use: dict | None) -> list[str]:
    """The answering models that are not the one currently held."""
    held = use["model"] if use else None
    return [name for name in responding if name != held]


def messages(outside: list[str]) -> list[str]:
    """One sentence with the remedy, or nothing when every answering model is held."""
    if not outside:
        return []
    return [t(
        "{names} answer(s) outside the lock (started by hand, or its use expired): "
        "run `nexgen local use <name>` to take it under the lock, or `nexgen local stop` to free the card",
        names=", ".join(outside),
    )]
