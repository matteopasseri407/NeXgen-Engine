"""Whether the save reminders are on, and whether each installed CLI carries them.

The switch is `save_reminders` in the private permission manifest (on unless it says false). One line
says which way it is; when it is on, one line per installed CLI says which reminder events that CLI
really has registered, read from the CLI's own files. Read-only.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.runtimes import REGISTRY
from nexgen_core.save_reminders import read_settings

#: What each CLI can carry: Claude the briefing, the compaction line and the end-of-session reminder;
#: Codex the last two; Antigravity only the end of the session (it has no compaction event); OpenCode
#: only the compaction line (it has no end-of-turn hook).
EXPECTED_EVENTS = {
    "claude": ("SessionStart", "PreCompact", "Stop"),
    "codex": ("PreCompact", "Stop"),
    "antigravity": ("SessionStart", "Stop"),
    "opencode": ("compaction",),
}

UNSUPPORTED_EVENT_NOTES = {
    "codex": "codex: no SessionStart briefing hook in this CLI; PreCompact and Stop are wired for save reminders.",
    "antigravity": (
        "antigravity: SessionStart runs on new sessions only (not on --resume), and this CLI has no "
        "PreCompact (compaction) event; SessionStart and Stop are wired for save reminders."
    ),
    "opencode": "opencode: no SessionStart or Stop hook in this CLI; only compaction is wired for save reminders.",
}


def unsupported_event_notes(home: Path, vault_data: Path) -> list[str]:
    """Truthful plan notes for installed CLIs whose harness lacks hooks for some reminder events."""
    if not read_settings(vault_data).enabled:
        return []
    notes: list[str] = []
    for runtime in REGISTRY.values():
        if runtime.is_installed(home) and runtime.name in UNSUPPORTED_EVENT_NOTES:
            notes.append(t(UNSUPPORTED_EVENT_NOTES[runtime.name]))
    return notes


def _no_reminder_reasons() -> dict[str, str]:
    """The served CLIs that carry no reminder, and why: `plan` says so in one line instead of staying silent."""
    return {
        "openclaw": t(
            "OpenClaw has no hook the engine registers: its guardrail plugin was removed, and the reminder went "
            "with it. Save by hand at the end of a session"
        ),
        "dsh": t(
            "DeepSeek Harness 0.2.2 ships no hook the engine can register: its Claude Code hook bridge is an optional "
            "package that the app does not install, so the engine registers none: save by hand at the end of a session"
        ),
    }


def reminder_gaps(home: Path, vault_data: Path) -> list[str]:
    """One line per installed CLI that cannot carry a save reminder; none when the reminders are off."""
    if not read_settings(vault_data).enabled:
        return []
    reasons = _no_reminder_reasons()
    return [
        f"{runtime.name}: {reasons[runtime.name]}"
        for runtime in REGISTRY.values()
        if runtime.name in reasons and runtime.is_installed(home)
    ]


def check_save_reminders(home: Path, vault_data: Path) -> list[CheckOutcome]:
    """The switch first, then one outcome per installed CLI when it is on."""
    settings = read_settings(vault_data)
    if not settings.enabled:
        return [CheckOutcome(
            id="save_reminders.switch",
            severity=Severity.OK,
            message=t("Save reminders are off (save_reminders: false in the permission manifest)."),
            action=t("Remove that line from the manifest to turn them on again."),
        )]
    outcomes = [CheckOutcome(
        id="save_reminders.switch",
        severity=Severity.OK,
        message=t(
            "Save reminders are on: a reminder at the end of a session with at least {count} tool calls and no "
            "vault write, and one before the context is summarized.",
            count=settings.threshold,
        ),
    )]
    for runtime in REGISTRY.values():
        if not runtime.is_installed(home) or runtime.name not in EXPECTED_EVENTS:
            continue
        missing = [e for e in EXPECTED_EVENTS[runtime.name] if e not in runtime.save_reminder_events(home)]
        if missing:
            outcomes.append(CheckOutcome(
                id=f"save_reminders.{runtime.name}",
                severity=Severity.WARN,
                message=t("{cli}: the save reminder is not registered for {events}.", cli=runtime.name, events=", ".join(missing)),
                action=t("Run 'nexgen sync' to register it. {cli} must also have been launched once on this machine.", cli=runtime.name),
            ))
            continue
        outcomes.append(CheckOutcome(
            id=f"save_reminders.{runtime.name}",
            severity=Severity.OK,
            message=t("{cli}: the save reminder is registered for {events}.", cli=runtime.name, events=", ".join(EXPECTED_EVENTS[runtime.name])),
        ))
    return outcomes
