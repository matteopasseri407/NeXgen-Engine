"""Which Orca bots of this computer get no save reminder at the end of a turn.

One job: set the bots Orca lists, each with its agent, against the CLIs here that really carry an
end-of-turn reminder, and name the ones left out in one warning. The bots come only from the public
`orca bot list --json`; without Orca, or without its answer, the check says nothing. Read-only.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import team_plan
from nexgen_core.checks.save_reminder_checks import without_end_reminder
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.save_reminders import read_settings

CHECK_ID = "save_reminders.bots"
#: Orca's agent names, and the CLI of this engine that carries each one's hooks.
AGENT_CLIS = {
    "claude": "claude", "codex": "codex", "antigravity": "antigravity", "opencode": "opencode",
    "opencode2": "opencode", "dsh": "dsh",
}


def check_bot_reminders(home: Path, vault_data: Path) -> CheckOutcome | None:
    """None when there is nothing to say; else a warning naming each bot and its agent."""
    if not read_settings(vault_data).enabled:
        return None
    bots = team_plan.read_orca().bots
    if not bots:
        return None
    # A CLI of the harness may be listed with its profiles, "dsh (name)": the name is the first word.
    bare = {line.split(" ")[0] for line in without_end_reminder(home)}
    left_out = []
    for bot in bots:
        agent = str(bot.get("agent") or "")
        if not agent or bot.get("on") or bot.get("server"):
            continue  # a bot of another computer is judged there
        cli = AGENT_CLIS.get(agent)
        if cli is None or cli in bare:
            left_out.append(f"{bot.get('name') or bot.get('id')} ({agent})")
    if not left_out:
        return None
    return CheckOutcome(
        id=CHECK_ID,
        severity=Severity.WARN,
        message=t("Orca bots with no save reminder at the end of a turn: {bots}.", bots=", ".join(left_out)),
        action=t("Run 'nexgen sync'; for an agent that has no such hook, ask the bot to save before you close."),
        shown=True,
    )
