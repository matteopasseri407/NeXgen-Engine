"""The doctor's answer about what 4.0 retired and this machine may still carry.

One job: name each leftover the sync could not, or must not, remove by itself, with the one thing to do about it.
A machine with nothing of the kind gets no line.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import retired_openclaw
from nexgen_core.i18n import t
from nexgen_core.mcp_render import load_json_object
from nexgen_core.paths import openclaw_config
from nexgen_core.report import CheckOutcome, Severity


def register(run, doc) -> None:
    """The one line `doctor_registry` needs for all of them."""
    home, state = doc.home, doc.state_dir
    run("retired.openclaw", lambda: check_openclaw_leftovers(home, state))


def check_openclaw_leftovers(home: Path, state_dir: Path) -> CheckOutcome | None:
    """The 3.x plugin and hourly job, on a machine that has OpenClaw."""
    if not retired_openclaw.present(home):
        return None
    folder, config_path = retired_openclaw.plugin_dir(home), openclaw_config(home)
    problems: list[str] = []
    actions: list[str] = []
    state = retired_openclaw.plugin_state(home)
    if state == "foreign":
        problems.append(t("{path} does not say it is the engine's plugin, so it was left in place", path=folder))
        actions.append(t("If you did not put it there, delete {path} and its 'nexgen' lines under plugins in {config}.",
                         path=folder, config=config_path))
    else:
        try:
            named = retired_openclaw.without_plugin(load_json_object(config_path)) is not None
        except ValueError:  # nexgen: allow reason="an unreadable configuration is the finding this check reports"
            problems.append(t("{path} could not be read, so the old plugin was not removed", path=config_path))
            actions.append(t("Remove 'nexgen' from plugins.allow and plugins.entries in {config}, then run 'nexgen sync'.",
                             config=config_path))
        else:
            if named or state == "ours":
                problems.append(t("the old NeXgen plugin is still installed"))
                actions.append(t("Run 'nexgen sync', then restart the OpenClaw gateway."))
    record = retired_openclaw.job_record(state_dir)
    if record.get("job") == "pending":
        problems.append(t("the hourly job {name} could not be removed ({reason})",
                          name=retired_openclaw.JOB_NAME, reason=record.get("reason", "")))
        actions.append(t("Run 'openclaw cron list --all', then 'openclaw cron rm <id>' for the job {name}.",
                         name=retired_openclaw.JOB_NAME))
    if problems:
        return CheckOutcome(
            id="retired.openclaw", severity=Severity.WARN,
            message=t("OpenClaw still carries pieces of an older NeXgen: {items}.", items="; ".join(problems)),
            action=" ".join(actions),
        )
    return CheckOutcome(id="retired.openclaw", severity=Severity.OK,
                        message=t("OpenClaw carries nothing from an older NeXgen"))
