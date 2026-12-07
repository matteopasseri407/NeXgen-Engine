"""The doctor's one line about the local models a machine declares.

One job: say whether `~/.config/nexgen/local-models.yaml` is usable. It speaks only when the file
exists (most machines declare no local model), and then checks what breaks a bot's first step: the
file parses, every start program and model file is found, no other program sits on a model's port,
and the models that answer together fit the card.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

CHECK_ID = "local.models"


def _warn(message: str, action: str) -> CheckOutcome:
    return CheckOutcome(id=CHECK_ID, severity=Severity.WARN, message=message, action=action)


def _broken(specs: list, path: Path, responding: list[str]) -> CheckOutcome | None:
    """The first thing that would make a start fail, or None."""
    from nexgen_local import preflight

    missing = [f"{spec.name} ({spec.start[0]})" for spec in specs if shutil.which(spec.start[0]) is None]
    if missing:
        return _warn(t("Start program not found for: {names}", names=", ".join(missing)),
                     t("Correct the `start` command of those models in {path}", path=path))
    absent = [f"{spec.name} ({spec.model_file})" for spec in specs
              if spec.model_file and not Path(spec.model_file).is_file()]
    if absent:
        return _warn(t("Model file not found for: {names}", names=", ".join(absent)),
                     t("Correct the `model` path of those models in {path}", path=path))
    served = {spec.port for spec in specs if spec.name in responding}
    taken = [f"{spec.name} ({spec.port})" for spec in specs
             if spec.engine and spec.port not in served and preflight.listening(spec.port)]
    if taken:
        return _warn(t("The port of these models is taken by something else: {names}", names=", ".join(taken)),
                     t("Free the port, or give the model another `port` in {path}", path=path))
    return None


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
        return _warn(exc.message, t("Fix {path}; docs/local-models.md shows a valid example", path=path))
    responding = model_slot.answering(specs)
    problem = _broken(specs, path, responding)
    if problem is not None:
        return problem
    together = model_slot.problems(responding, specs)
    if together:
        return _warn(together[0], t("Run `nexgen local stop`, then `nexgen local use <name>`"))
    message = (t("{count} local models declared, their start programs exist, at most one answers", count=len(specs))
               if len(responding) < 2 else
               t("{count} local models declared, {running} answer and fit the card together",
                 count=len(specs), running=len(responding)))
    return CheckOutcome(id=CHECK_ID, severity=Severity.OK, message=message)
