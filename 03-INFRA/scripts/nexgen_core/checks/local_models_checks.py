"""The doctor's one line about the local models a machine declares.

One job: say whether `~/.config/nexgen/local-models.yaml` is usable. It speaks only when the file
exists (most machines declare no local model), and then checks the things that break a bot's first
step: the file parses, every start program is found, no two models answer at once on a card that
holds one, and none answers outside the lock `nexgen local use` takes.
"""
from __future__ import annotations

import shutil

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

CHECK_ID = "local.models"


def check_local_models() -> CheckOutcome | None:
    """None when no file is declared; else green, or a warning naming what to fix."""
    from nexgen_local import model_slot
    from nexgen_local.models_config import ModelsConfigError, load_models, models_file

    path = models_file()
    if not path.is_file():
        return None
    try:
        specs = load_models(path)
    except ModelsConfigError as exc:
        return CheckOutcome(
            id=CHECK_ID, severity=Severity.WARN, message=exc.message,
            action=t("Fix {path}; docs/local-models.md shows a valid example", path=path),
        )
    missing = [f"{spec.name} ({spec.start[0]})" for spec in specs if shutil.which(spec.start[0]) is None]
    if missing:
        return CheckOutcome(
            id=CHECK_ID, severity=Severity.WARN,
            message=t("Start program not found for: {names}", names=", ".join(missing)),
            action=t("Correct the `start` command of those models in {path}", path=path),
        )
    # `status` is read-only and already judges both: two at once, and one that nobody holds.
    wrong = model_slot.status(specs).payload["problems"]
    if wrong:
        return CheckOutcome(
            id=CHECK_ID, severity=Severity.WARN, message="; ".join(wrong),
            action=t("Run `nexgen local stop`, then `nexgen local use <name>`"),
        )
    return CheckOutcome(
        id=CHECK_ID, severity=Severity.OK,
        message=t("{count} local models declared, their start programs exist, at most one answers", count=len(specs)),
    )
