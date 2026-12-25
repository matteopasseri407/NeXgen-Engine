"""Whether the save reminders are on, and whether each installed CLI carries them.

The switch is `save_reminders` in the private permission manifest (on unless it says false). One line
says which way it is; when it is on, one line per installed CLI says which reminder events that CLI
really has registered, read from the CLI's own files, whether the deployed scripts answer and whether
the CLI will run them; one more line counts the sessions that never saved. Read-only.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.checks.save_reminder_probe import broken_scripts
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_state_dir
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.runtimes import REGISTRY
from nexgen_core.save_reminders import node_available, read_settings
from nexgen_core.unsaved_sessions import age_days, open_sessions

#: What each CLI can carry: Claude the briefing, the instructions for a summary, and the end-of-turn reminder;
#: Codex a line before a summary and the end; Antigravity the briefing and the
#: end (it has no compaction event); OpenCode
#: the compaction line and its end-of-turn events; DeepSeek Harness the briefing and the end of the
#: session, and only in the profiles that have its hook bridge.
EXPECTED_EVENTS = {
    "claude": ("SessionStart", "PreCompact", "Stop"),
    "codex": ("PreCompact", "Stop"),
    "antigravity": ("SessionStart", "Stop"),
    "opencode": ("compaction", "Stop"),
    "dsh": ("SessionStart", "Stop"),
}

UNSUPPORTED_EVENT_NOTES = {
    "codex": "codex: no SessionStart briefing hook in this CLI; PreCompact and Stop are wired for save reminders.",
    "antigravity": (
        "antigravity: this CLI has no PreCompact (compaction) event; SessionStart and Stop are wired for save "
        "reminders, and both were seen working, the start also on a session resumed with --conversation."
    ),
    "opencode": "opencode: no SessionStart hook in this CLI; compaction and the end of a turn are wired for save reminders.",
    "dsh": (
        "dsh: its hook bridge has no PreCompact (compaction) event; SessionStart and Stop are wired in the "
        "profiles that have the bridge, and SessionStart may miss the first request."
    ),
}


def unsupported_event_notes(home: Path, vault_data: Path) -> list[str]:
    """Truthful plan notes for installed CLIs whose harness lacks hooks for some reminder events."""
    if not read_settings(vault_data).enabled:
        return []
    notes: list[str] = []
    for runtime in REGISTRY.values():
        if runtime.is_installed(home) and runtime.name in UNSUPPORTED_EVENT_NOTES and _hookable(runtime.name, home):
            notes.append(t(UNSUPPORTED_EVENT_NOTES[runtime.name]))
    return notes


def _hookable(name: str, home: Path) -> bool:
    """Whether this CLI has somewhere to hook: a started Antigravity, a Harness profile with the bridge package."""
    if name == "antigravity":
        return REGISTRY[name].has_run(home)
    if name != "dsh":
        return True
    from nexgen_core.runtimes.dsh_hooks import profile_states

    return any(bridge for _profile, bridge, _row in profile_states(home))


def _dsh_gap(home: Path) -> str | None:
    """The harness, profile by profile: which are linked, which wait for a sync, which lack the bridge."""
    from nexgen_core.runtimes.dsh_hooks import BRIDGE_PACKAGE, PROTOCOL_PACKAGE, profile_states

    states = profile_states(home)
    linked = [name for name, bridge, row in states if bridge and row]
    waiting = [name for name, bridge, row in states if bridge and not row]
    bare = [name for name, bridge, _row in states if not bridge]
    parts = []
    if linked:
        parts.append(t("linked in {profiles}", profiles=", ".join(linked)))
    if waiting:
        parts.append(t("not linked yet in {profiles} ('nexgen sync' links them)", profiles=", ".join(waiting)))
    if bare or not states:
        parts.append(t(
            "no hook bridge in {profiles}, so save by hand there: it is an optional package, add it with "
            "'dsh plugin --profile <name> add {package}@<v> {protocol}@<v>' (<v> is what 'dsh --version' prints), "
            "then 'nexgen sync'",
            profiles=", ".join(bare) or t("any profile"), package=BRIDGE_PACKAGE, protocol=PROTOCOL_PACKAGE,
        ))
    return "; ".join(parts) if waiting or bare or not states else None


def _no_reminder_reasons() -> dict[str, str]:
    """The served CLIs that carry no reminder, and why: `plan` says so in one line instead of staying silent."""
    return {
        "openclaw": t(
            "OpenClaw has no hook the engine registers: its guardrail plugin was removed, and the reminder went "
            "with it. Save by hand at the end of a session"
        ),
    }


def without_end_reminder(home: Path) -> list[str]:
    """The installed CLIs where nothing asks to save when a session ends: no hook, not registered, or no bridge."""
    bare: list[str] = []
    for runtime in REGISTRY.values():
        name = runtime.name
        if not runtime.is_installed(home):
            continue
        if "Stop" not in EXPECTED_EVENTS.get(name, ()):
            bare.append(name)
        elif name == "dsh":
            from nexgen_core.runtimes.dsh_hooks import profile_states

            states = profile_states(home)
            profiles = [profile for profile, bridge, row in states if not (bridge and row)]
            if profiles or not states:
                bare.append(f"{name} ({', '.join(profiles)})" if profiles else name)
        elif "Stop" not in runtime.save_reminder_events(home) or "Stop" in runtime.untrusted_reminders(home):
            bare.append(name)
    return bare


def _end_coverage(home: Path) -> CheckOutcome:
    """One line naming them all. A note, not a warning: for some of these there is no hook to install."""
    bare = without_end_reminder(home)
    return CheckOutcome(
        id="save_reminders.session_end",
        severity=Severity.OK,
        message=t("No save reminder at the end of a session on this computer: {clis}. Save by hand there.", clis=", ".join(bare))
        if bare else t("Every installed CLI has a save reminder at the end of a session."),
    )


#: Past this many days a session nobody distilled is a warning: the CLI may soon delete its log.
UNSAVED_WARN_DAYS = 7


def _unsaved(home: Path) -> CheckOutcome:
    """One line: how many sessions did real work and never saved, and how old the oldest one is."""
    waiting = open_sessions(resolve_state_dir(home))
    if not waiting:
        return CheckOutcome(id="save_reminders.unsaved", severity=Severity.OK,
                            message=t("No session is waiting to be saved."))
    days = age_days(waiting[0])
    return CheckOutcome(
        id="save_reminders.unsaved",
        severity=Severity.WARN if days > UNSAVED_WARN_DAYS else Severity.OK,
        message=t("Sessions that did work and saved nothing: {count}, the oldest from {days} days ago.",
                  count=len(waiting), days=days),
        action=t("List them with 'nexgen vault unsaved', then ask a bot to write to the Vault what is missing."),
        shown=True,
    )


def reminder_gaps(home: Path, vault_data: Path) -> list[str]:
    """One line per installed CLI that cannot carry a save reminder; none when the reminders are off."""
    if not read_settings(vault_data).enabled:
        return []
    reasons = _no_reminder_reasons()
    if REGISTRY["dsh"].is_installed(home) and (dsh := _dsh_gap(home)):
        reasons["dsh"] = dsh
    return [
        f"{runtime.name}: {reasons[runtime.name]}"
        for runtime in REGISTRY.values()
        if runtime.name in reasons and runtime.is_installed(home)
    ]


def reminder_actions(home: Path, vault_data: Path) -> list[str]:
    """What a sync would link or unlink in the harness's profiles, for `plan`."""
    if not REGISTRY["dsh"].is_installed(home):
        return []
    from nexgen_core.runtimes.dsh_hooks import pending

    link, unlink = pending(home, read_settings(vault_data).deployed)
    actions = []
    if link:
        actions.append(t("[save reminders] dsh: would link them in profiles {profiles}", profiles=", ".join(link)))
    if unlink:
        actions.append(t("[save reminders] dsh: would remove them from profiles {profiles}", profiles=", ".join(unlink)))
    return actions


def _without_node(home: Path) -> CheckOutcome:
    """The reminders are Node scripts: without it a registered hook cannot start, and none is registered anew."""
    left = [r.name for r in REGISTRY.values() if r.is_installed(home) and r.save_reminder_events(home)]
    return CheckOutcome(
        id="save_reminders.node",
        severity=Severity.BROKEN if left else Severity.WARN,
        message=t("{clis}: the save reminder is registered but cannot start, because Node.js is not on PATH.",
                  clis=", ".join(left)) if left
        else t("Save reminders are not active: they need Node.js, which is not on PATH."),
        action=t("Install Node.js, then run 'nexgen sync'."),
        shown=True,
    )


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
    if not node_available():
        return [_without_node(home)]
    outcomes = [CheckOutcome(
        id="save_reminders.switch",
        severity=Severity.OK,
        message=t(
            "Save reminders are on: from {count} tool calls with no vault write, the assistant is asked to save at "
            "the end of a turn, again every 40 more calls and at most 4 times in a session.",
            count=settings.threshold,
        ),
    )]
    for runtime in REGISTRY.values():
        if not runtime.is_installed(home) or runtime.name not in EXPECTED_EVENTS or not _hookable(runtime.name, home):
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
        if broken := broken_scripts(runtime.name, runtime.reminder_dir(home)):
            outcomes.append(CheckOutcome(
                id=f"save_reminders.{runtime.name}",
                severity=Severity.BROKEN,
                message=t("{cli}: the save reminder is registered but does not run: {files} is missing or broken.",
                          cli=runtime.name, files=", ".join(broken)),
                action=t("Run 'nexgen sync' to put the files back, then 'nexgen doctor' again."),
            ))
            continue
        if skipped := runtime.untrusted_reminders(home):
            outcomes.append(CheckOutcome(
                id=f"save_reminders.{runtime.name}",
                severity=Severity.WARN,
                message=t("{cli}: the save reminder is written for {events} but not accepted, so Codex skips it.",
                          cli=runtime.name, events=", ".join(skipped)),
                action=t("Run /hooks inside Codex and trust the NeXgen save reminder hooks."),
                shown=True,
            ))
            continue
        outcomes.append(CheckOutcome(
            id=f"save_reminders.{runtime.name}",
            severity=Severity.OK,
            message=t("{cli}: the save reminder is registered for {events}.", cli=runtime.name, events=", ".join(EXPECTED_EVENTS[runtime.name])),
        ))
    outcomes.append(_end_coverage(home))
    outcomes.append(_unsaved(home))
    return outcomes
