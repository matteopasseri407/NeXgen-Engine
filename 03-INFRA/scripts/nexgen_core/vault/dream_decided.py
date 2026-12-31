"""What Dreaming already decided, read from the proposals it saved: no second register.

One job: hold back an operation on a note that an earlier pass proposed or refused, while the
notes it rests on are byte for byte the same. A change to any of them opens the question again.
"""
from __future__ import annotations

import json
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.vault.dream_ops import Operation

#: Only operations on notes come back by themselves: a memory row is shown to the model once.
KINDS = ("unisci", "archivia", "collega")
DECIDED = ("valid", "invalid", "applied")


def _signature(kind: str, fingerprints: dict) -> tuple:
    """The operation and the content of the notes it read, whichever way a merge points."""
    return kind, tuple(sorted((path, value) for path, value in fingerprints.items() if value))


def _failed(state: Path) -> set[tuple[str, str]]:
    """(proposal, kind) pairs whose application broke down: nobody decided anything there."""
    found = set()
    for path in (state / "diary").glob("*.json"):
        entry = json.loads(path.read_text(encoding="utf-8"))
        found.update((entry.get("proposal"), op["op"]) for op in entry.get("operations", [])
                     if op.get("status") == "failed")
    return found


def _past(state: Path) -> dict[tuple, str]:
    """Every decision in the saved proposals, with the proposal that holds it."""
    failed = _failed(state)
    found: dict[tuple, str] = {}
    for path in sorted((state / "proposals").glob("*.json")):
        tranche = json.loads(json.loads(path.read_text(encoding="utf-8"))["tranche"])
        for op in tranche["operations"]:
            if (op["kind"] in KINDS and op["status"] in DECIDED and op.get("fingerprints")
                    and (path.stem, op["kind"]) not in failed):
                found.setdefault(_signature(op["kind"], op["fingerprints"]), path.stem)
    return found


def hold_back(operations: list[Operation], state: Path) -> None:
    """Mark as skipped what an earlier pass already put to the person or refused."""
    past = _past(state)
    for operation in operations:
        if operation.kind not in KINDS or operation.status not in DECIDED:
            continue
        proposal = past.get(_signature(operation.kind, operation.fingerprints))
        if proposal and operation.fingerprints:
            operation.status = "skipped"
            operation.reason = t("Already in proposal {id}; it comes back when the note changes.", id=proposal)
