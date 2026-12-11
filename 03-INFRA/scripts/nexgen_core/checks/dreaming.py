"""Check the model executable only on a machine that has configured Dreaming."""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.vault.dream_config import DreamConfigError, config_path, load


def check_dreaming(vault: Path) -> CheckOutcome | None:
    """Keep disabled installations quiet and warn when the operator must fix the command."""
    action = t("Check model.command in {path}.", path=config_path(vault))
    try:
        command = load(vault).model_command
    except DreamConfigError as exc:
        return CheckOutcome(id="dreaming", severity=Severity.WARN, message=str(exc), action=action)
    if not command:
        return None
    if shutil.which(command[0]):
        return CheckOutcome(id="dreaming", severity=Severity.OK, message=t("Dreaming found its model command."))
    return CheckOutcome(id="dreaming", severity=Severity.WARN,
                        message=t("Dreaming cannot find its model command."), action=action)
