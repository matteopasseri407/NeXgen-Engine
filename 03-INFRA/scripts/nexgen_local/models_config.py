"""The local models this machine declares: where the file lives and what a valid one says.

One job: read `local-models.yaml` and turn it into checked `ModelSpec` rows, or say in one
sentence what is wrong. It never starts, stops or probes anything: `model_slot` does that.
A model is served by llama.cpp (`engine: llama.cpp`), by Strata (`engine: strata`) or started and
stopped by the person's own commands.

The file is per machine (what runs on a 12 GB card is not what runs on another), so it lives
beside the other per-machine config, `~/.config/nexgen/`, outside the repository and outside the
shared Vault. `NEXGEN_LOCAL_MODELS` points at another file (tests, a second profile).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import yaml

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

from . import llama_cpp, strata_engine

#: Hosts a health address may name: a model server is reached on this machine or not at all.
LOCAL_HOSTS = ("127.0.0.1", "localhost")
DEFAULT_START_TIMEOUT = 180
MAX_START_TIMEOUT = 900
_KEYS = {"name", "start", "stop", "health", "opencode_model", "note", "start_timeout_seconds", "vram_gb"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ModelsConfigError(Exception):
    """The declaration is missing or wrong; `code` is the JSON error name."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ModelSpec:
    name: str
    start: tuple[str, ...]
    stop: tuple[str, ...] | None
    health: str
    opencode_model: str
    note: str
    start_timeout: int
    port: int = 0
    vram_gb: float | None = None
    #: Set only for a model the engine knows how to serve (`llama_cpp`, `strata_engine`).
    engine: str = ""
    program: str = ""
    model_file: str = ""
    ctx: int | None = None
    gpu_layers: int | None = None
    preset: str = ""
    sampling: tuple[tuple[str, float], ...] = ()
    args: tuple[str, ...] = ()
    profile: str = ""
    served_model: str = ""
    #: The NAME of the variable holding the server's key, for a server that asks for one; never the key.
    api_key_env: str = ""


def models_file(home: Path | None = None) -> Path:
    """Where this machine's declaration lives."""
    override = os.environ.get("NEXGEN_LOCAL_MODELS")
    return Path(override) if override else resolve_home(home) / ".config" / "nexgen" / "local-models.yaml"


def load_models(path: Path | None = None) -> list[ModelSpec]:
    """The declared models in file order, or `ModelsConfigError` naming the first problem."""
    path = path or models_file()
    document = read_document(path)
    rows = document.get("models") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        raise _invalid(t("`models` must be a list of models"))
    specs: list[ModelSpec] = []
    for index, row in enumerate(rows, 1):
        spec = _parse(row, index)
        if any(spec.name == seen.name for seen in specs):
            raise _invalid(t("Model '{name}' is declared twice", name=spec.name))
        specs.append(spec)
    return specs


def card_vram(path: Path | None = None) -> float | None:
    """`gpu_vram_gb` of the file: the video memory the person gives to models, when they said."""
    document = read_document(path or models_file())
    value = document.get("gpu_vram_gb") if isinstance(document, dict) else None
    return _gigabytes(value, "gpu_vram_gb")


def read_document(path: Path) -> object:
    """The file as YAML reads it, or `ModelsConfigError` when it is absent or unreadable."""
    if not path.is_file():
        raise ModelsConfigError(
            "no_models_file",
            t("No local models are declared: create {path} (an example is in docs/local-models.md)", path=path),
        )
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise _invalid(t("{path} is not valid YAML: {error}", path=path, error=(str(exc).splitlines() or ["?"])[0])) from exc


def _invalid(message: str) -> ModelsConfigError:
    return ModelsConfigError("invalid_config", message)


def _gigabytes(value: object, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= 10_000:
        raise _invalid(t("`{field}` must be a number of gigabytes", field=field))
    return float(value)


def _parse(row: object, index: int) -> ModelSpec:
    """One declared model: served by llama.cpp when it names an `engine`, else by the person's own commands."""
    if not isinstance(row, dict):
        raise _invalid(t("Model #{index} must be a mapping with name, start, health and opencode_model", index=index))
    name = row.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        raise _invalid(t("Model #{index} needs a `name` of letters, digits, dots, dashes or underscores", index=index))
    note = row.get("note", "")
    if not isinstance(note, str):
        raise _invalid(t("Model '{name}': `note` must be text", name=name))
    common = {"name": name, "note": note.strip(), "start_timeout": _timeout(row, name),
              "vram_gb": _gigabytes(row.get("vram_gb"), "vram_gb")}
    return _served_by_engine(row, name, common) if "engine" in row else _own_commands(row, name, common)


def _served_by_engine(row: dict, name: str, common: dict) -> ModelSpec:
    """A llama.cpp or Strata entry: the commands and addresses follow from its fields."""
    strata = row.get("engine") == strata_engine.ENGINE
    try:
        fields = strata_engine.fields(row) if strata else llama_cpp.fields(row)
    except ValueError as exc:
        raise _invalid(t("Model '{name}': {problem}", name=name, problem=exc)) from exc
    if strata:
        if "start_timeout_seconds" not in row:
            common = {**common, "start_timeout": strata_engine.DEFAULT_START_TIMEOUT}
        start, stop = strata_engine.commands(fields, common["start_timeout"])
    else:
        start, stop = llama_cpp.argv(name, fields), None
    served = fields["served_model"] or name
    return ModelSpec(
        **common, **fields, start=start, stop=stop, health=f"http://127.0.0.1:{fields['port']}/health",
        opencode_model=f"{llama_cpp.provider_id(name)}/{served}",
    )


def _own_commands(row: dict, name: str, common: dict) -> ModelSpec:
    """An entry with the person's own start and stop commands, checked field by field."""
    unknown = sorted(set(row) - _KEYS)
    if unknown:
        raise _invalid(t("Model '{name}' has unknown fields: {fields}", name=name, fields=", ".join(map(str, unknown))))
    start = _argv(row.get("start"), name, "start", required=True)
    stop = _argv(row.get("stop"), name, "stop", required=False)
    opencode_model = row.get("opencode_model")
    if not isinstance(opencode_model, str) or not opencode_model.strip():
        raise _invalid(t("Model '{name}' needs an `opencode_model` (the name OpenCode calls it by)", name=name))
    health = _health(row.get("health"), name)
    return ModelSpec(
        **common, start=start, stop=stop, health=health, port=urlparse(health).port or 0,
        opencode_model=opencode_model.strip(),
    )


def _argv(value: object, name: str, field: str, *, required: bool) -> tuple[str, ...] | None:
    """A command as a list of arguments; a single string is refused, because it would need a shell."""
    if value is None and not required:
        return None
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item for item in value):
        raise _invalid(t("Model '{name}': `{field}` must be a list of arguments, not a single string", name=name, field=field))
    return tuple(value)


def _health(value: object, name: str) -> str:
    """The address to ask whether the model answers: http on this machine only."""
    parsed = urlparse(value) if isinstance(value, str) else None
    if parsed is None or parsed.scheme != "http":
        raise _invalid(t("Model '{name}': `health` must be an http address, like http://127.0.0.1:8080/v1/models", name=name))
    if parsed.hostname not in LOCAL_HOSTS:
        raise _invalid(t("Model '{name}': `health` must point to this machine (127.0.0.1 or localhost)", name=name))
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port is None:
        raise _invalid(t("Model '{name}': `health` needs a port, like http://127.0.0.1:8080/v1/models", name=name))
    return str(value)


def _timeout(row: dict, name: str) -> int:
    value = row.get("start_timeout_seconds", DEFAULT_START_TIMEOUT)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_START_TIMEOUT:
        raise _invalid(t("Model '{name}': `start_timeout_seconds` must be a whole number from 1 to {max}", name=name, max=MAX_START_TIMEOUT))
    return value
