"""The local models this machine declares: where the file lives and what a valid one says.

One job: read `local-models.yaml` and turn it into checked `ModelSpec` rows, or say in one
sentence what is wrong. It never starts, stops or probes anything: `model_slot` does that.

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

#: Hosts a health address may name: a model server is reached on this machine or not at all.
LOCAL_HOSTS = ("127.0.0.1", "localhost")
DEFAULT_START_TIMEOUT = 180
MAX_START_TIMEOUT = 900
_KEYS = {"name", "start", "stop", "health", "opencode_model", "note", "start_timeout_seconds"}
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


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


def models_file() -> Path:
    """Where this machine's declaration lives."""
    override = os.environ.get("NEXGEN_LOCAL_MODELS")
    return Path(override) if override else resolve_home() / ".config" / "nexgen" / "local-models.yaml"


def load_models(path: Path | None = None) -> list[ModelSpec]:
    """The declared models in file order, or `ModelsConfigError` naming the first problem."""
    path = path or models_file()
    if not path.is_file():
        raise ModelsConfigError(
            "no_models_file",
            t("No local models are declared: create {path} (an example is in docs/local-models.md)", path=path),
        )
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise _invalid(t("{path} is not valid YAML: {error}", path=path, error=(str(exc).splitlines() or ["?"])[0])) from exc
    rows = document.get("models") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not rows:
        raise _invalid(t("`models` must be a non-empty list of models"))
    specs: list[ModelSpec] = []
    for index, row in enumerate(rows, 1):
        spec = _parse(row, index)
        if any(spec.name == seen.name for seen in specs):
            raise _invalid(t("Model '{name}' is declared twice", name=spec.name))
        specs.append(spec)
    return specs


def _invalid(message: str) -> ModelsConfigError:
    return ModelsConfigError("invalid_config", message)


def _parse(row: object, index: int) -> ModelSpec:
    """One declared model, checked field by field."""
    if not isinstance(row, dict):
        raise _invalid(t("Model #{index} must be a mapping with name, start, health and opencode_model", index=index))
    name = row.get("name")
    if not isinstance(name, str) or not _NAME.match(name):
        raise _invalid(t("Model #{index} needs a `name` of letters, digits, dots, dashes or underscores", index=index))
    unknown = sorted(set(row) - _KEYS)
    if unknown:
        raise _invalid(t("Model '{name}' has unknown fields: {fields}", name=name, fields=", ".join(map(str, unknown))))
    start = _argv(row.get("start"), name, "start", required=True)
    stop = _argv(row.get("stop"), name, "stop", required=False)
    opencode_model = row.get("opencode_model")
    if not isinstance(opencode_model, str) or not opencode_model.strip():
        raise _invalid(t("Model '{name}' needs an `opencode_model` (the name OpenCode calls it by)", name=name))
    note = row.get("note", "")
    if not isinstance(note, str):
        raise _invalid(t("Model '{name}': `note` must be text", name=name))
    return ModelSpec(
        name=name, start=start, stop=stop, health=_health(row.get("health"), name),
        opencode_model=opencode_model.strip(), note=note.strip(), start_timeout=_timeout(row, name),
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
