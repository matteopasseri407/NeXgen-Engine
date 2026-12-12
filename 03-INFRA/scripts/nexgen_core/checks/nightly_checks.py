"""What the last optional nightly pass left behind, for the doctor.

One job: say when the last night pass failed, or when a step had to go back to the version that
worked, in one line with one command. It reads the record the pass writes; it never starts a
model, a download or a restart.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import nightly
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

STEP_LABELS = {"cli": "agent CLIs", "orca": "the Orca server", "dream": "Dreaming"}
ACTION = "nexgen nightly status"


def _repair(item: dict) -> str:
    """The one command that puts a broken CLI back on the version that worked."""
    package, before = item.get("package"), item.get("before")
    if package and before:
        return f"npm install -g {package}@{before}"
    return "nexgen nightly run --only cli"


def _failed(steps: dict) -> list[tuple[str, str, str]]:
    """The steps that failed or went back, the reason, and the command that repairs a broken CLI."""
    found: list[tuple[str, str, str]] = []
    cli = steps.get("cli") or {}
    broken = [(name, item) for name, item in (cli.get("items") or {}).items()
              if item.get("status") in nightly.FAILED_STEP]
    if cli.get("result") == "problems" or broken:
        if broken:
            name, item = broken[0]
            reason = f"{name}: {item.get('why') or item.get('status')}"
            repair = _repair(item)
        else:
            reason, repair = str(cli.get("why") or t("one CLI did not answer")), ""
        found.append(("cli", reason, repair))
    for name in ("orca", "dream"):
        step = steps.get(name) or {}
        if step.get("status") in nightly.FAILED_STEP:
            found.append((name, str(step.get("why") or step.get("status")), ""))
    return found


def check_nightly(state_dir: Path) -> CheckOutcome:
    """A shown warning after a failed or undone pass; silence when it worked or was never run."""
    record = nightly.read(state_dir=state_dir)
    last = record.get("last") if isinstance(record.get("last"), dict) else {}
    if not last:
        if record.get("enabled"):
            return CheckOutcome(
                id="nightly.last", severity=Severity.UNDETERMINED, shown=True,
                message=t("The night pass is on but has not run yet, so its result is unknown."),
                action=t("Run '{command}' once to try it now.", command="nexgen nightly run"))
        return CheckOutcome(id="nightly.last", severity=Severity.SKIPPED,
                            message=t("The optional night pass has never run here."))
    failed = _failed(last.get("steps") or {})
    if not failed:
        return CheckOutcome(id="nightly.last", severity=Severity.OK,
                            message=t("The last nightly pass did not fail ({at}).", at=last.get("at", "?")))
    parts = [f"{STEP_LABELS.get(name, name)}: {reason}" for name, reason, _repair in failed]
    repairs = [repair for _name, _reason, repair in failed if repair]
    action = (
        t("Run '{command}' to put the version that worked back, then 'nexgen nightly run --only cli'.",
          command=repairs[0])
        if repairs else
        t("Run '{command}' to see the whole result, then 'nexgen nightly run' to try again.", command=ACTION)
    )
    return CheckOutcome(
        id="nightly.last", severity=Severity.WARN, shown=True,
        message=t("The last nightly pass left a problem: {problems}.", problems="; ".join(parts)[:400]),
        action=action,
    )
