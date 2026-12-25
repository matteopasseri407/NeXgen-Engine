"""What the last `nexgen update` on this machine left behind, and whether the next one can check what it installs.

One job: the doctor's lines about updates. An update that was cut off, or that failed and could not go back, is a thing
to fix, with its version and the command that finishes it. One that was undone is a warning: the machine is whole, on
the version before. An update that is running says nothing of itself: it compares the doctor's failures before and
after, and its own past must not count there.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core import release_trust, update_channel, updater_lock, updater_record
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

#: The one command that finishes, repairs or tries again.
REPAIR = "nexgen update --yes"


def check_last_update(state_dir: Path) -> CheckOutcome | None:
    journal, record = updater_lock.read_journal(state_dir), updater_record.latest(state_dir)
    if updater_lock.running(state_dir):
        return None
    if journal:
        return _to_finish(journal, record)
    if record.get("outcome") not in ("rolled_back", "rollback_failed"):
        return None
    message = t(
        "The last update, to {target}, was undone: {reason}.", target=record.get("to") or "?",
        reason=updater_record.reason(str(record.get("step", "")), str(record.get("cause", ""))),
    ) if record["outcome"] == "rolled_back" else _not_undone(record.get("to") or "?", record)
    severity = Severity.WARN if record["outcome"] == "rolled_back" else Severity.BROKEN
    return CheckOutcome("update.last", severity, message, action=REPAIR, shown=True)


def _not_undone(target: str, record: dict) -> str:
    why = updater_record.reason(str(record.get("step", "")), str(record.get("cause", "")))
    return t("The last update, to {target}, failed and could not be undone: {reason}.", target=target, reason=why)


def _to_finish(journal: dict, record: dict) -> CheckOutcome:
    """An update left half way: its journal is still there and no update is running."""
    target = str(journal.get("target_label") or "?")
    failed = record.get("outcome") == "rollback_failed" and journal.get("step") == "rollback"
    message = _not_undone(target, record) if failed else t(
        "The update to {target} was cut off before it finished. Your notes and files are safe.", target=target,
    )
    return CheckOutcome("update.last", Severity.BROKEN, message, action=REPAIR, shown=True)


def check_signature_tool(state_dir: Path) -> CheckOutcome | None:
    """Speaks only where gpg is missing: what that means for the updates of this machine, and how to install it."""
    if release_trust.gpg_binary() is not None:
        return None
    channel = update_channel.read_channel(state_dir)
    if channel == update_channel.DEFAULT_CHANNEL:
        message = t("gpg is not installed: updates still arrive, but nobody checks that they are signed by who makes NeXgen.")
    else:
        message = t("Updates are stopped on this machine: the {channel} channel installs only signed versions, and gpg, which checks the signature, is not installed.", channel=channel)
    return CheckOutcome("update.signature_tool", Severity.WARN, message, action=_install_gpg(), shown=True)


def _install_gpg() -> str:
    from nexgen_core.bootstrap import package_hint

    if os.name == "nt":
        return "winget install GnuPG.GnuPG"
    hint = package_hint()
    return f"{hint} {'gpg2' if 'zypper' in hint else 'gnupg'}"
