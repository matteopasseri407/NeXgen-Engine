"""The doctor's one line about the local models a machine declares.

One job: say whether `~/.config/nexgen/local-models.yaml` is usable. It speaks only when the file
exists (most machines declare no local model), and then checks what breaks a bot's first step: the
file parses, every start program and model file is found, no other program sits on a model's port,
the models that answer together fit the card, none that `nexgen local use` did not start answers outside
the lock it takes (one it started and left running is only said), and for Strata and Unsloth models the program's own settings can be read and are not contradicted.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core import deposit_env, key_files, local_keys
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
    keyless = [spec for spec in specs
               if spec.engine == unsloth_engine.ENGINE and not local_keys.value(spec.api_key_env)]
    if keyless:
        return _warn(t("No Unsloth API key here for: {names}", names=", ".join(spec.name for spec in keyless)),
                     t("Create an API key in Unsloth Studio, then run `nexgen secret set {variable}`",
                       variable=keyless[0].api_key_env))
    return None


def _bot_keys(specs: list) -> CheckOutcome | None:
    """A chat bot that cannot receive its server's key: Orca starts it without this computer's variables."""
    adapted = [spec for spec in specs if spec.chat and spec.api_key_env]
    stored = deposit_env.read_deposit()
    absent = [spec for spec in adapted if not stored.get(spec.api_key_env)]
    if absent:
        return _warn(
            t("The chat bot cannot receive its key, not in this computer's deposit: {names}",
              names=", ".join(f"{spec.name} ({spec.api_key_env})" for spec in absent)),
            t("Run `nexgen sync` (it copies Strata's own key), or `nexgen secret set {variable}`",
              variable=absent[0].api_key_env))
    behind = [spec.name for spec in adapted if not key_files.holds(spec.api_key_env)]
    if behind:
        return _warn(t("The chat bot cannot receive its key until the next sync: {names}", names=", ".join(behind)),
                     t("Run `nexgen sync`"))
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


def _gate(specs: list) -> CheckOutcome | None:
    """A gate that is declared but does not answer: its models' clients would find nothing on its port."""
    from nexgen_local import gate

    gated = [spec for spec in specs if spec.gate]
    silent = [spec.name for spec in gated if not gate.answers(spec.gate.port, spec.name)]
    if silent:
        return _warn(t("The local model gate does not answer for: {names}", names=", ".join(silent)),
                     t("Run `nexgen local gate start`, or `nexgen local gate install` to start it at logon"))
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
    problem = _broken(specs, path, responding) or _bot_keys(specs) or _own_settings(specs, path) or _gate(specs)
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
