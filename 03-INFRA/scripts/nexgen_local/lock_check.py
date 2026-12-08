"""What `nexgen local status` says about a model that runs outside the one-at-a-time lock.

One job: name the models that answer without being held by `nexgen local use`. Only `use` takes the lock; a model
started by hand, or one whose use has expired, answers with no live use behind it and the card may then hold two. The
programs of the models are not touched: this only reads what answers and what is marked in use, and puts the remedy
in the message, so a bot that reads `status --json` finds the field and the fix in one place. The doctor also asks
which of those are provably servers `use` itself started: for it they are left running, not outside the lock.
"""
from __future__ import annotations

from nexgen_core.i18n import t

from . import llama_cpp, slot_state
from .model_process import is_ours
from .models_config import ModelSpec


def outside_the_lock(responding: list[str], held: set[str]) -> list[str]:
    """The answering models that no live use holds."""
    return [name for name in responding if name not in held]


def messages(outside: list[str]) -> list[str]:
    """One sentence with the remedy, or nothing when every answering model is held."""
    if not outside:
        return []
    return [t(
        "{names} answer(s) outside the lock (started by hand, or its use expired): "
        "run `nexgen local use <name>` to take it under the lock, or `nexgen local stop` to free the card",
        names=", ".join(outside),
    )]


def started_by_use(specs: list[ModelSpec], outside: list[str]) -> list[str]:
    """Those of `outside` whose recorded process is running and is the server itself.

    Only llama.cpp and own-command entries: Strata and Unsloth serve from a process of their own program."""
    return [spec.name for spec in specs if spec.name in outside and spec.engine in ("", llama_cpp.ENGINE)
            and is_ours(slot_state.started(spec.name))]


def left_running(name: str) -> str:
    """What the doctor says of a server `use` started whose use is over."""
    minutes = slot_state.ended_minutes(name)
    if minutes is None:
        return t("{name} is still running with no use on record: `nexgen local stop` frees the card", name=name)
    return t("{name} is still running, its use ended {minutes} min ago: `nexgen local stop` frees the card",
             name=name, minutes=minutes)
