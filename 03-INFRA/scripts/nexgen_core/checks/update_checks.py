"""What the last `nexgen update` on this machine left behind.

One job: say that the newest attempt that moved the engine was undone, with the reason its record keeps. A warning,
never a failure: the update compares the doctor's failures before and after, and its own past must not count there.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import updater_record
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity


def check_last_update(state_dir: Path) -> CheckOutcome | None:
    record = updater_record.latest(state_dir)
    if record.get("outcome") not in ("rolled_back", "rollback_failed"):
        return None
    why = updater_record.reason(str(record.get("step", "")), str(record.get("cause", "")))
    message = (
        t("The last update, to {target}, was undone: {reason}.", target=record.get("to", "?"), reason=why)
        if record["outcome"] == "rolled_back" else
        t("The last update, to {target}, failed and could not be undone: {reason}.", target=record.get("to", "?"), reason=why)
    )
    return CheckOutcome("update.last", Severity.WARN, message, action="nexgen update", shown=True)
