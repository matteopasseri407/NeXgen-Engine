"""What Dreaming may touch, and where the model that judges it comes from.

One job: read `<Vault>/03-INFRA/agent-universal-layer/dreaming.yaml` into a
frozen value object with conservative defaults, so the command carries neither a
vendor nor a person's folder name in code. A missing file is not an error: the
defaults are the contract.

Environment:
  NEXGEN_DREAM_CONFIG   another config file (an absolute path, or `~`).
"""
from __future__ import annotations

import os
import shlex
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any

import yaml

from nexgen_core.errors import NexgenError
from nexgen_core.vault.groom import resolve_archive_root

CONFIG_REL = "03-INFRA/agent-universal-layer/dreaming.yaml"
MODES = ("applica", "proponi")
DEFAULT_EXCLUDE_FOLDERS = (
    "99-secrets", "secret", "secrets", "finance", "finances", "identity",
    "identity-documents", "mail", "email",
)
DEFAULT_EXCLUDE_PREFIXES = (
    "03-INFRA/agent-universal-layer/",
    "03-INFRA/vault-grooming-playbook.md",
    "99-INDEX/",
)
DEFAULT_EXCLUDE_TAGS = ("secret", "secrets", "finance", "finances", "identity", "identity-documents", "mail")
DEFAULT_PROMOTE_FOLDER = "01-NOTES"
DEFAULT_MIN_BOTS = 2
DEFAULT_MAX_OPERATIONS = 20
DEFAULT_MAX_NOTES = 25
DEFAULT_MAX_ROWS = 40
DEFAULT_BACKLOG_NOTES = 10
DEFAULT_FIRST_RUN_DAYS = 7
DEFAULT_MODEL_TIMEOUT = 300
ROW_REMOVAL_DENOMINATOR = 5


def row_removal_limit(total_rows: int) -> int:
    """Share the existing removal limit between the prompt and the validated plan."""
    return max(1, total_rows // ROW_REMOVAL_DENOMINATOR)


class DreamConfigError(NexgenError, ValueError):
    """The Dreaming configuration cannot be used as written."""


@dataclass(frozen=True)
class DreamConfig:
    """One pass's boundaries. Everything a person may want to change is here."""

    mode: str = "proponi"
    model_command: tuple[str, ...] = ()
    model_timeout: int = DEFAULT_MODEL_TIMEOUT
    promote_folder: str = DEFAULT_PROMOTE_FOLDER
    archive_root: str = ""
    exclude_folders: tuple[str, ...] = DEFAULT_EXCLUDE_FOLDERS
    exclude_prefixes: tuple[str, ...] = DEFAULT_EXCLUDE_PREFIXES
    exclude_tags: tuple[str, ...] = DEFAULT_EXCLUDE_TAGS
    exclude_bots: tuple[str, ...] = field(default_factory=tuple)
    max_operations: int = DEFAULT_MAX_OPERATIONS
    max_notes: int = DEFAULT_MAX_NOTES
    max_rows: int = DEFAULT_MAX_ROWS
    backlog_notes: int = DEFAULT_BACKLOG_NOTES
    first_run_days: int = DEFAULT_FIRST_RUN_DAYS
    bots_root: str = ""
    min_bots: int = DEFAULT_MIN_BOTS


def _text(value: Any, default: str) -> str:
    """A non-empty string, or the default when the value is missing or blank."""
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def _positive(value: Any, default: int, name: str) -> int:
    """An integer of at least one; every limit has to leave one operation possible."""
    if value is None:
        return default
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise DreamConfigError(f"{name} must be an integer, got {value!r}") from exc
    if number < 1:
        raise DreamConfigError(f"{name} must be at least 1, got {number}")
    return number


def _names(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    """A list of names, lowercased and without empty entries."""
    if value is None:
        return default
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise DreamConfigError(f"expected a list of names, got {value!r}")
    return tuple(str(item).strip().lower() for item in value if str(item).strip())


def _command(value: Any) -> tuple[str, ...]:
    """The model command as an argument list; a plain string is split like a shell would."""
    if value is None:
        return ()
    if isinstance(value, str):
        parts = shlex.split(value)
    elif isinstance(value, (list, tuple)):
        parts = [str(part) for part in value]
    else:
        raise DreamConfigError(f"model.command must be a list or a string, got {value!r}")
    return tuple(part for part in parts if part)


def _relative(value: str, name: str) -> str:
    """A Vault-relative folder: no absolute path and no way out of the Vault."""
    path = Path(value.replace("\\", "/"))
    if (path.is_absolute() or PureWindowsPath(value).anchor or not path.parts
            or any(part.startswith(".") or ":" in part for part in path.parts)):
        raise DreamConfigError(f"{name} must stay inside the Vault, got {value!r}")
    return path.as_posix().strip("/")


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    """A nested section, or an empty one when it was not written."""
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise DreamConfigError(f"{name} must be a mapping, got {type(value).__name__}")
    return value


def from_mapping(data: Mapping[str, Any], vault: Path) -> DreamConfig:
    """Build the config from the YAML mapping, applying the defaults to what is absent."""
    model = _mapping(data.get("model"), "model")
    exclude = _mapping(data.get("exclude"), "exclude")
    limits = _mapping(data.get("limits"), "limits")
    promote = _mapping(data.get("promote"), "promote")
    min_bots = promote.get("min_bots")
    if min_bots is not None and type(min_bots) not in (int, str):
        raise DreamConfigError("promote.min_bots must be an integer")
    mode = _text(data.get("mode"), "proponi").lower()
    if mode not in MODES:
        raise DreamConfigError(f"mode must be one of {', '.join(MODES)}, got {mode!r}")
    archive_root = _text(data.get("archive_root"), "")
    if archive_root:
        archive_root = _relative(archive_root, "archive_root")
    else:
        archive_root = _relative(resolve_archive_root(vault), "archive_root")
    return DreamConfig(
        mode=mode,
        model_command=_command(model.get("command")),
        model_timeout=_positive(model.get("timeout_seconds"), DEFAULT_MODEL_TIMEOUT, "model.timeout_seconds"),
        promote_folder=_relative(_text(data.get("promote_folder"), DEFAULT_PROMOTE_FOLDER), "promote_folder"),
        archive_root=archive_root,
        exclude_folders=_names(exclude.get("folders"), DEFAULT_EXCLUDE_FOLDERS),
        exclude_prefixes=_names(exclude.get("prefixes"), DEFAULT_EXCLUDE_PREFIXES),
        exclude_tags=_names(exclude.get("tags"), DEFAULT_EXCLUDE_TAGS),
        exclude_bots=_names(exclude.get("bots"), ()),
        max_operations=_positive(limits.get("operations"), DEFAULT_MAX_OPERATIONS, "limits.operations"),
        max_notes=_positive(limits.get("notes"), DEFAULT_MAX_NOTES, "limits.notes"),
        max_rows=_positive(limits.get("rows"), DEFAULT_MAX_ROWS, "limits.rows"),
        backlog_notes=_positive(limits.get("backlog_notes"), DEFAULT_BACKLOG_NOTES, "limits.backlog_notes"),
        first_run_days=_positive(limits.get("first_run_days"), DEFAULT_FIRST_RUN_DAYS, "limits.first_run_days"),
        bots_root=_text(data.get("bots_root"), ""),
        min_bots=_positive(min_bots, DEFAULT_MIN_BOTS, "promote.min_bots"),
    )


def config_path(vault: Path, override: str | None = None) -> Path:
    """The file to read: an explicit path, the environment's, or the Vault's own."""
    chosen = override or os.environ.get("NEXGEN_DREAM_CONFIG")
    if chosen:
        return Path(chosen).expanduser()
    return vault / CONFIG_REL


def load(vault: Path, override: str | None = None) -> DreamConfig:
    """Read the config, or return the defaults when the file was never written."""
    path = config_path(vault, override)
    if not path.is_file():
        return from_mapping({}, vault)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise DreamConfigError(f"Could not read {path}: {exc}") from exc
    if data is None:
        return from_mapping({}, vault)
    if not isinstance(data, Mapping):
        raise DreamConfigError(f"The root of {path} must be a mapping")
    return from_mapping(data, vault)
