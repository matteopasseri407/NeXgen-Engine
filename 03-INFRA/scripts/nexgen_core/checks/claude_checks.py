"""Whether Claude Code syncs the account's claude.ai plugins at startup.

Claude Code syncs the claude.ai plugins of the account into every session by
default (``syncClaudeAiPlugins`` absent or true). That is an account-level
choice the engine never writes, but it slows every session, so the doctor
reports it as a warning with the one-line remedy.
"""
from __future__ import annotations

import json
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import claude_settings
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.runtimes.claude import ClaudeRuntime

CHECK_ID = "claude.ai_plugins"
SYNC_SETTING = "syncClaudeAiPlugins"


def check_claude_ai_plugins(home: Path) -> CheckOutcome | None:
    """Warn when Claude Code syncs the account's claude.ai plugins at startup.

    Silent when Claude Code is not installed or has never written its settings:
    there is no plugin sync to judge. A settings file that cannot be read or is
    not an object is undetermined rather than broken, since the engine only
    reads it.
    """
    if not ClaudeRuntime().is_installed(home):
        return None
    path = claude_settings(home)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return CheckOutcome(
            id=CHECK_ID,
            severity=Severity.UNDETERMINED,
            message=t("Could not read Claude Code settings at {path}: {error}", path=path, error=exc),
        )
    if not isinstance(data, dict):
        return CheckOutcome(
            id=CHECK_ID,
            severity=Severity.UNDETERMINED,
            message=t("Could not read Claude Code settings at {path}: the root is not an object.", path=path),
        )
    if data.get(SYNC_SETTING) is False:
        return CheckOutcome(
            id=CHECK_ID,
            severity=Severity.OK,
            message=t("Claude Code does not sync your claude.ai plugins at startup."),
        )
    return CheckOutcome(
        id=CHECK_ID,
        severity=Severity.WARN,
        message=t("Claude Code syncs your claude.ai plugins at every startup, which slows every session."),
        action=t('Set "syncClaudeAiPlugins": false in {path}.', path=path),
    )
