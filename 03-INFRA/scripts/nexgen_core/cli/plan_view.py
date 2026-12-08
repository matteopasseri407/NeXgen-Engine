"""The human view of the sync plan, `nexgen plan` without `--json`.

One job: turn the plan object into the lines a person reads. It decides nothing: `nexgen_core.plan`
computes the plan, and the JSON view prints that object as it is.
"""
from __future__ import annotations

from nexgen_core.i18n import t
from nexgen_core.marks import safe_text
from nexgen_core.plan import SyncPlan


def print_plan(plan: SyncPlan) -> None:
    """The header, what an apply would change, then what is aligned, waiting or not checked."""
    print(t("Plan for {vault} (engine {version}, branch {branch}, commit {commit})",
            vault=plan.vault, version=plan.engine_version,
            branch=plan.branch or "?", commit=plan.commit or "?"))
    if plan.memory:
        print(safe_text(f"  {plan.memory['message']}"))
    for note in plan.git_notes:
        print(f"  git: {note}")
    if plan.drift:
        print(t("DRIFT: an apply would change or unblock the following:"))
        for action in plan.planned_actions:
            print(f"  -> {action}")
    else:
        print(t("No drift in the probed domains (see 'not checked here' below for the rest)."))
    for line in plan.in_sync:
        print(t("  aligned: {line}", line=line))
    for line in plan.needs_attention:
        print(t("  needs attention: {line}", line=line))
    for line in plan.not_checked:
        print(t("  not checked here: {line}", line=line))
    for line in plan.local_models:
        print(t("  local models: {line}", line=line))
