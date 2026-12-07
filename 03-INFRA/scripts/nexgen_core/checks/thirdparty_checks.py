"""The doctor's one line about third-party updates: what waits for a yes, what needs a look.

One job: make the guardian's verdict visible where the owner already looks. Until this existed, the
verdict file was read only by `nexgen info`, so a machine could sit with eight
held updates for a year and `nexgen doctor` stayed green and silent.

It never fetches and never applies: it reads the two files the hourly watch leaves behind, and the
policies are the ones `thirdparty_status` derives, so this line and that command can never disagree.
It is a WARN at most: a pending update is not a broken machine and must never change the exit code.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import extensions, thirdparty_status, thirdparty_summary
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

#: How many names a single doctor line may carry before it becomes a paragraph.
NAMES_ON_A_LINE = 4


def _names(items: list[thirdparty_status.Item]) -> str:
    listed = ", ".join(item.name for item in items[:NAMES_ON_A_LINE])
    rest = len(items) - NAMES_ON_A_LINE
    return listed + (t(" and {count} more", count=rest) if rest > 0 else "")


def check_thirdparty_updates(vault: Path, home: Path, engine_root: Path, state_dir: Path) -> CheckOutcome:
    """How many third-party items are ready to move, and how many wait for a person."""
    data = extensions.collect(home=home, vault_data=vault, engine_root=engine_root, state_dir=state_dir)
    items = thirdparty_status.build(data)
    if not items:
        return CheckOutcome(
            id="thirdparty.updates",
            severity=Severity.OK,
            message=t("No third-party skill or MCP server is declared on this machine."),
        )
    ready = [item for item in items if item.policy in (thirdparty_status.AUTO, thirdparty_status.YES)]
    looking = [item for item in items if item.policy == thirdparty_status.LOOK]
    if ready:
        return CheckOutcome(
            id="thirdparty.updates",
            severity=Severity.WARN,
            message=t("Third-party updates cleared and waiting for one yes ({count}): {names}.",
                      count=len(ready), names=_names(ready)),
            action=t("Run '{command}': it raises every cleared pin and says what it did.",
                     command="' and '".join(sorted({thirdparty_status.UPDATE[item.kind] for item in ready}))),
        )
    if looking:
        return CheckOutcome(
            id="thirdparty.updates",
            severity=Severity.WARN,
            message=t("Third-party updates that need a look first ({count}): {names}.",
                      count=len(looking), names=_names(looking)),
            action=t("Run 'nexgen thirdparty status': one line per item, with the exact thing that moves it."),
        )
    if data.get("upstream_checked_at") is None:
        return CheckOutcome(
            id="thirdparty.updates",
            severity=Severity.UNDETERMINED,
            message=t("Upstream versions have not been checked on this machine yet."),
            action=t("The hourly watch does it, or run '{command}' now.", command=thirdparty_status.CHECK),
        )
    return CheckOutcome(
        id="thirdparty.updates",
        severity=Severity.OK,
        message=t("No third-party update is waiting ({count} items watched).", count=len(items)),
    )


def check_thirdparty_last_update(state_dir: Path) -> CheckOutcome:
    """When third-party items last moved on this machine, how many did, and how many wait.

    Read from the one file every update run leaves behind, so a machine whose updates stopped for weeks
    says so in the doctor instead of staying green and silent.
    """
    last = thirdparty_summary.read_state(state_dir)["last"]
    if last is None:
        return CheckOutcome(
            id="thirdparty.last_update",
            severity=Severity.OK,
            message=t("No third-party update has been recorded on this machine yet."),
        )
    age = extensions.age_text(last.get("checked_at")) or "?"
    message = t("Last third-party update {age} ago: {updated} updated, {waiting} waiting.",
                age=age, updated=len(last.get("updated") or []), waiting=len(last.get("waiting") or []))
    if last.get("rolled_back"):
        return CheckOutcome(
            id="thirdparty.last_update",
            severity=Severity.WARN,
            message=message + " " + t("{count} put back because something got worse.", count=len(last["rolled_back"])),
            action=t("Read why with 'nexgen skills update --check --json', or approve the item again when you are sure."),
        )
    return CheckOutcome(id="thirdparty.last_update", severity=Severity.OK, message=message)
