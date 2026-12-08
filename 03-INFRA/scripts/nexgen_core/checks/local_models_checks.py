"""The doctor's one line about the local models a machine declares.

One job: say whether `~/.config/nexgen/local-models.yaml` is usable. It speaks only when the file
exists (most machines declare no local model), and then checks what breaks a bot's first step: the
file parses, every start program and model file is found, no other program sits on a model's port,
the models that answer together fit the card, none that `nexgen local use` did not start answers outside
the lock it takes (one it started and left running is only said), and for Strata and Unsloth models the program's own settings can be read and are not contradicted.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

CHECK_ID = "local.models"


def _warn(message: str, action: str) -> CheckOutcome:
    return CheckOutcome(id=CHECK_ID, severity=Severity.WARN, message=message, action=action)


def _own_settings(specs: list, path: Path) -> CheckOutcome | None:
    """A Strata or Unsloth model whose settings cannot be read, or a declaration that says otherwise."""
    from nexgen_local import unsloth_engine

    unread = [spec.source_problem for spec in specs if spec.source_problem]
    if unread:
        return _warn(unread[0], t("Save the model's settings in Strata or Unsloth Studio, and check {path}", path=path))
    drift = [t("{name}: the declaration says {key} {declared}, the program's own settings say {actual} ({source})",
               name=spec.name, key=key, declared=declared, actual=actual, source=spec.ctx_source)
             for spec in specs for key, declared, actual in spec.drift]
    if drift:
        return _warn("; ".join(drift), t("Take those fields out of {path}: the program's own settings are used", path=path))
    keyless = [spec.name for spec in specs
               if spec.engine == unsloth_engine.ENGINE and not os.environ.get(spec.api_key_env)]
    if keyless:
        return _warn(t("No Unsloth API key in the environment for: {names}", names=", ".join(keyless)),
                     t("Create an API key in Unsloth Studio and set it in the variable named by `api_key_env`"))
    return None


def _broken(specs: list, path: Path, responding: list[str]) -> CheckOutcome | None:
    """The first thing that would make a start fail, or None."""
    from nexgen_local import preflight, unsloth_engine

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
             if spec.engine and spec.port not in served and preflight.listening(spec.port)
             and not (spec.engine == unsloth_engine.ENGINE and unsloth_engine.server_up(spec.port))]
    if taken:
        return _warn(t("The port of these models is taken by something else: {names}", names=", ".join(taken)),
                     t("Free the port, or give the model another `port` in {path}", path=path))
    return None


def check_local_models() -> CheckOutcome | None:
    """None when no file is declared; else green, or a warning naming what to fix."""
    from nexgen_local import lock_check, model_slot
    from nexgen_local.models_config import ModelsConfigError, load_models, models_file

    path = models_file()
    if not path.is_file():
        return None
    try:
        specs = load_models(path)
    except ModelsConfigError as exc:
        return _warn(exc.message, t("Fix {path}; docs/local-models.md shows a valid example", path=path))
    # `status` is read-only and already judges both: models that do not fit together, and one nobody holds.
    state = model_slot.status(specs).payload
    responding = [row["name"] for row in state["models"] if row["responding"]]
    problem = _broken(specs, path, responding) or _own_settings(specs, path)
    if problem is not None:
        return problem
    ours = lock_check.started_by_use(specs, state["outside_the_lock"])
    foreign = [name for name in state["outside_the_lock"] if name not in ours]
    wrong = model_slot.problems(responding, specs) + lock_check.messages(foreign)
    left = [lock_check.left_running(name) for name in ours]
    if wrong:
        return _warn("; ".join([*wrong, *left]), t("Run `nexgen local stop`, then `nexgen local use <name>`"))
    message = (t("{count} local models declared, their start programs exist, at most one answers", count=len(specs))
               if len(responding) < 2 else
               t("{count} local models declared, {running} answer and fit the card together",
                 count=len(specs), running=len(responding)))
    contexts = [t("{name} context {ctx} from {source}", name=spec.name, ctx=spec.ctx, source=spec.ctx_source)
                for spec in specs if spec.ctx_source]
    message = "; ".join([message, *left, *contexts])
    return CheckOutcome(id=CHECK_ID, severity=Severity.OK, message=message)
