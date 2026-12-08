"""The doctor before and after an update, the stack rebuild between them, and the closing summary.

One job: run the machine's own checks around the merge and turn their numbers into what the update reports. Each
function takes the `updater` module's view first (so a test that replaces `updater._doctor` or `_run` still does);
`updater.py` keeps the names as one-line wrappers.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from nexgen_core import update_channel
from nexgen_core.i18n import t
from nexgen_core.updater_errors import UpdateError
from nexgen_core.updater_steps import Report


def doctor(u, entry: list[str], *, data_repo: Path) -> tuple[int | None, int]:
    result = u._run([*entry, "doctor", "--summary"], cwd=data_repo, check=False)
    if result.stdout:
        print(result.stdout.rstrip())
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    text = f"{result.stdout}\n{result.stderr}"
    counts = {name: re.search(rf"\b{name}=(\d+)\b", text) for name in ("FAIL", "OK", "WARN")}
    number = {name: int(found.group(1)) if found else None for name, found in counts.items()}
    return DoctorOutcome(number["FAIL"], result.returncode, number["OK"], number["WARN"])


def first_problem(u, entry: list[str], *, data_repo: Path) -> str:
    """What the first broken check of the doctor says: the summary the update reads carries numbers only."""
    result = u._run([*entry, "doctor", "--json"], cwd=data_repo, check=False)
    try:
        return str(json.loads(result.stdout)["broken"][0]["message"])
    except (ValueError, KeyError, IndexError, TypeError):  # nexgen: allow reason="no readable list means no name to add to the reason"
        return ""


def readable(u, outcome: tuple, *, label: str) -> None:
    """A doctor summary the update can reason about, or the refusal that says why not."""
    fail, returncode = outcome
    if fail is None:
        raise UpdateError(f"{label} doctor did not return a readable FAIL summary")
    if returncode != 0 and fail == 0:
        raise UpdateError(f"{label} doctor returned an inconsistent result")


def doctor_counts(u, outcome: tuple) -> dict[str, int | None]:
    """The `fail`, `ok` and `warn` numbers of a doctor run, for the report."""
    return {"fail": outcome[0], "ok": getattr(outcome, "ok", None), "warn": getattr(outcome, "warn", None)}


def redeploy_stacks(
    u,
    *,
    engine_repo: Path,
    data_repo: Path,
    state_dir: Path,
    previous_head: str,
    target: update_channel.TargetPlan,
) -> list[str]:
    """Rebuilds the deployed stack this update moved, on the machine that runs it.

    It runs before the final doctor on purpose. The doctor measures the deployed
    commit, so a stack that did not rebuild is a failure of *this* update and is
    undone with it, engine and container together: a machine that serves new
    code from an engine it then rolled back would be the half-new machine the
    updater exists to prevent. The deploy has already put its own container back
    on the image that worked when it fails, so the rollback below starts from a
    consistent server.
    """
    from nexgen_core.deploy import after_update

    deployed = after_update.deploy_after_update(
        engine_repo=engine_repo, vault_data=data_repo, state_dir=state_dir,
        previous_head=previous_head or target.rev, target_rev=target.rev,
    )
    if deployed:
        print(f"\nRedeployed on this server: {', '.join(deployed)}.")
    return deployed


def report_success(u, report: Report, target: update_channel.TargetPlan, post_fail: int | None) -> None:
    """The end of a good update, in five lines at most: where from and to, how long, what changed, the doctor."""
    if post_fail == 0:
        print(f"\nNeXgen Engine {target.label} installed: doctor reports no failures.")
    else:
        print(f"\nNeXgen Engine {target.label} installed with no new doctor failures ({post_fail} pre-existing).")
    seconds = round(time.monotonic() - report.started)
    print(t("From {origin} to {target} in {seconds}s.", origin=report.from_version, target=target.label, seconds=seconds))
    if report.rollback_command:
        print(t("To go back to the commit before this update: {command}", command=report.rollback_command))
    for note in report.notes:
        print(note)
    after, before = report.doctor.get("after"), report.doctor.get("before")
    if after and before:
        print(t(
            "Doctor: {fail} fail, {ok} ok, {warn} warn (before: {before_fail} fail).",
            fail=after["fail"], ok=after["ok"], warn=after["warn"], before_fail=before["fail"],
        ))


class DoctorOutcome(tuple):
    """`(fail, returncode)` as the doctor step has always returned it, plus the other two counts it printed."""

    def __new__(cls, fail: int | None, returncode: int, ok: int | None = None, warn: int | None = None):
        outcome = super().__new__(cls, (fail, returncode))
        outcome.ok, outcome.warn = ok, warn
        return outcome
