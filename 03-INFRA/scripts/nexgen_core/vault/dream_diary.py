"""Keep Dreaming's local journal and render its operation verdicts for the reader."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from nexgen_core.cli import machine_out
from nexgen_core.files import write_private_text
from nexgen_core.i18n import t
from nexgen_core.vault.dream_ops import Operation


def _record(op: Operation) -> dict:
    """Keep enough detail for a morning summary without copying note or memory text."""
    return {"op": op.kind, "refs": list(op.refs), "paths": list(op.paths), "status": op.status,
            "why": op.why, "reason": op.reason, "commit": op.commit if op.status == "applied" else "",
            "memory": op.memory}


def write(state: Path, stamp: str, payload: dict, operations: list[Operation]) -> dict:
    """Leave a dated entry for this pass and a private pointer to it."""
    directory = state / "diary"
    filename = f"{stamp}-{uuid4().hex}.json"
    payload = {**payload, "created": stamp, "operations": [_record(op) for op in operations]}
    write_private_text(directory / filename, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    write_private_text(directory / "latest", filename + "\n")
    return payload


def read(state: Path) -> dict:
    """Read the most recent pass, including failures and passes with nothing to review."""
    folder = state / "diary"
    marker = folder / "latest"
    if not marker.is_file():
        return {"ok": False, "error": t("Dreaming has no diary entry yet.")}
    name = marker.read_text(encoding="utf-8").strip()
    if not name or Path(name).name != name or not name.endswith(".json"):
        return {"ok": False, "error": t("Dreaming could not read the last diary entry.")}
    return json.loads((folder / name).read_text(encoding="utf-8"))


def show(payload: dict, output=print, *, as_json: bool = False) -> None:
    """Show one line per operation, with a reason and any memory outcome."""
    if as_json:
        machine_out.emit(payload)
        return
    if payload.get("error"):
        output(t("Dreaming: {error}", error=payload["error"]))
    if payload.get("proposal"):
        output(t("Dreaming proposal {id}", id=payload["proposal"]))
    operations = payload.get("operations", [])
    for op in operations:
        output(_line(op))
    if not operations and not payload.get("error"):
        output(t("Dreaming: nothing to change."))


def _line(op: dict) -> str:
    """Describe the approved action and the result in the current locale."""
    labels = {"promuovi": t("Promote"), "unisci": t("Merge"), "archivia": t("Archive"),
              "collega": t("Repair link")}
    statuses = {"valid": t("Awaiting approval"), "invalid": t("Refused"), "applied": t("Applied"),
                "skipped": t("Skipped"), "failed": t("Failed")}
    reasons = {"promuovi": t("The fact belongs in the shared Vault."),
               "unisci": t("The notes cover the same subject."), "archivia": t("The note is inactive."),
               "collega": t("The old destination is broken.")}
    action = labels.get(op["op"], t("Unknown operation"))
    paths = ", ".join(op["paths"] or op["refs"])
    reason = op["reason"] or op["why"] or reasons.get(op["op"], "")
    reason = " ".join(reason.split())
    if op["memory"] == "retained":
        reason = f"{reason} {t('Orca did not confirm removal. The remaining copies stay in bot memory.')}"
    return t("{status}: {action} {paths}. {reason}", status=statuses[op["status"]],
             action=action, paths=paths, reason=reason).strip()
