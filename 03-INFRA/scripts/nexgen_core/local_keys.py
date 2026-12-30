"""The key of a local model's server: where it is read from, and how it reaches the chat bot.

One job: get each key to whoever needs it without a person copying it. A command reads the variable named
by `api_key_env` from its environment, then from this computer's deposit. Strata generates its server's key
itself, so for a Strata model with the chat adapter that key is copied into this computer's deposit, and
again whenever Strata changes it. Every adapter model's key is then written to its private file
(`key_files`). No value is ever printed.
"""
from __future__ import annotations

import os
from pathlib import Path

from nexgen_core import deposit_env, key_files
from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.mcp_render import local_providers
from nexgen_local import own_config, strata_engine
from nexgen_local.models_config import ModelSpec


def value(name: str) -> str:
    """The key this process uses: its own environment first, else this computer's deposit."""
    return (os.environ.get(name) or deposit_env.read_deposit().get(name, "")) if name else ""


def adapters(home: Path | None = None) -> list[ModelSpec]:
    """The models declared with the chat adapter; none when the declaration is absent or broken."""
    return [spec for spec in local_providers.declared(home) or [] if spec.chat]


def adapter_names(home: Path | None = None) -> set[str]:
    return {spec.api_key_env for spec in adapters(home) if spec.api_key_env}


def _strata_keys(specs: list[ModelSpec]) -> dict[str, dict[str, str]]:
    """For each variable name, the Strata models that name it and the key each one's server has now."""
    found: dict[str, dict[str, str]] = {}
    for spec in specs:
        if spec.engine == strata_engine.ENGINE and (key := own_config.strata_key(spec.profile)):
            found.setdefault(spec.api_key_env, {})[spec.name] = key
    return found


def _store(variable: str, key: str, models: str) -> list[str]:
    """Put Strata's key in this computer's part of the store and publish it; the lines to show."""
    from nexgen_core.secrets_store import layout as store_layout
    from nexgen_core.secrets_store import operations, publish
    from nexgen_core.secrets_store.age_cli import SecretsError

    try:
        layout = store_layout.current()
        operations.set_value(layout, variable, key, this_host=True)
    except (SecretsError, NexgenError, OSError) as exc:
        return [t("{models}: Strata's key was not saved on this computer: {why}", models=models, why=exc)]
    _published, why = publish.publish(layout)
    said = t("{models}: Strata's key saved on this computer as {variable}", models=models, variable=variable)
    return [said, why] if why else [said]


def bring(home: Path | None = None) -> list[str]:
    """Copy Strata's keys when they differ, refresh every adapter model's key file; what to tell the person."""
    specs = adapters(home)
    if not specs:
        return []
    lines: list[str] = []
    for variable, by_model in sorted(_strata_keys(specs).items()):
        models = ", ".join(sorted(by_model))
        if len(set(by_model.values())) > 1:
            lines.append(t("{models} have different Strata keys: give each its own `api_key_env`", models=models))
            continue
        key = next(iter(by_model.values()))
        if deposit_env.read_deposit().get(variable) != key:
            lines += _store(variable, key, models)
    try:
        lines += key_files.refresh(spec.api_key_env for spec in specs if spec.api_key_env)
    except OSError as exc:
        lines.append(t("The key files of the chat bots were not written: {why}", why=exc))
    return lines
