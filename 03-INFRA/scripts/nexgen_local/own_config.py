"""The settings a model runs with, read from the program that owns them (Strata, Unsloth Studio).

One job: say the context (and, for Strata, the port and model name) the person set INSIDE that program.
It is read again every time the declaration is loaded, never copied into the declaration: a copy goes
stale the day the person changes a setting there. Everything is opened read-only. The one secret ever
returned is the key of Strata's own server, by `strata_key`, to be put in this computer's deposit; it is
never printed or logged.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

#: The table row of Unsloth Studio's database that holds each model's saved run settings.
UNSLOTH_SETTING = "openai_api_auto_switch_overrides"


class SourceError(Exception):
    """The program's own settings cannot be read; the message says where it looked."""


@dataclass(frozen=True)
class Source:
    ctx: int
    #: The file and the field the context comes from, as a person would look for it.
    origin: str
    port: int | None = None
    model: str = ""
    #: The sampling saved in the program, as the request fields of its OpenAI-compatible API.
    sampling: tuple[tuple[str, float], ...] = ()


def strata_profile_dir() -> Path:
    """Where Strata saves its profiles: the same three places, in the order Strata itself looks."""
    explicit = os.environ.get("STRATA_PROFILE_DIR")
    if explicit:
        return Path(explicit).expanduser()
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        return (Path(base) if base else resolve_home() / "AppData" / "Roaming") / "Strata" / "profiles"
    return Path(os.environ.get("XDG_CONFIG_HOME") or resolve_home() / ".config") / "strata" / "profiles"


def _strata_saved(profile: str) -> tuple[dict, dict]:
    """The saved profile and the run config it names, as Strata wrote them."""
    saved = json.loads((strata_profile_dir() / f"{profile}.json").read_text(encoding="utf-8-sig"))
    return saved, json.loads(Path(saved["source_config"]).read_text(encoding="utf-8-sig"))


def strata_slot_dir(profile: str) -> str:
    """Where this profile's server saves conversations (`slot_save_path`), or "" when it does not say."""
    try:
        path = _strata_saved(profile)[1].get("slot_save_path")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # nexgen: allow reason="an unreadable profile is reported by `strata`, which reads the same files"
        return ""
    return path if isinstance(path, str) and Path(path).is_absolute() else ""


def strata_key(profile: str) -> str:
    """The key Strata generated for this profile's server, or "" when it has none or cannot be read."""
    try:
        saved, run = _strata_saved(profile)
        key = (saved.get("overrides") or {}).get("api_key") or run.get("api_key")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # nexgen: allow reason="an unreadable profile is reported by `strata`, which reads the same files"
        return ""
    return key.strip() if isinstance(key, str) else ""


def strata(profile: str) -> Source:
    """The saved profile names a run config: its `--max-context`, port and model name are what Strata serves."""
    saved_file = strata_profile_dir() / f"{profile}.json"
    try:
        saved = json.loads(saved_file.read_text(encoding="utf-8-sig"))
        run_file = Path(saved["source_config"])
        run = json.loads(run_file.read_text(encoding="utf-8-sig"))
        args = run["args"]
        flags = [index for index, arg in enumerate(args[:-1]) if arg == "--max-context"]
        ctx = int(args[flags[-1] + 1])
        port = (saved.get("overrides") or {}).get("port", run.get("port"))
        model = run.get("model_name")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise SourceError(t("Strata profile '{profile}' cannot be read from {path} ({error})",
                            profile=profile, path=saved_file, error=type(exc).__name__)) from exc
    return Source(ctx=ctx, origin=f"{run_file} (args --max-context)",
                  port=port if isinstance(port, int) and port > 0 else None,
                  model=model if isinstance(model, str) else "")


def unsloth_database() -> Path:
    home = os.environ.get("UNSLOTH_STUDIO_HOME", "").strip()
    return (Path(home).expanduser() if home else resolve_home() / ".unsloth" / "studio") / "studio.db"


def _saved_row(database: Path, model: str) -> tuple[str, dict]:
    """The saved settings of `model` (`repo:QUANT`), matched as Unsloth does: exact, else one case-blind match."""
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as connection:
        found = connection.execute("SELECT value_json FROM app_settings WHERE key = ?", (UNSLOTH_SETTING,)).fetchone()
    rows = json.loads(found[0]) if found else {}
    keys = [model] if model in rows else [key for key in rows if key.casefold() == model.casefold()]
    if len(keys) != 1:
        raise KeyError(model)
    return keys[0], rows[keys[0]]


#: Studio's name of each saved sampling value, and the request field its API takes it as.
UNSLOTH_SAMPLING = {
    "temperature": "temperature", "topP": "top_p", "topK": "top_k", "minP": "min_p",
    "repetitionPenalty": "repetition_penalty", "presencePenalty": "presence_penalty",
}


def _unsloth_sampling(database: Path, model: str) -> tuple[tuple[str, float], ...]:
    """Studio's chat settings with this model's own values on top; none when Studio saved none."""
    try:
        with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as connection:
            saved = dict(connection.execute(
                "SELECT key, value_json FROM chat_settings WHERE key IN ('inferenceParams', 'inferenceParamsByModel')"))
        values = dict(json.loads(saved.get("inferenceParams", "{}")))
        by_model = json.loads(saved.get("inferenceParamsByModel", "{}"))
        repo = model.partition(":")[0].casefold()
        for key, own in by_model.items():
            if key.casefold() == repo:
                values.update(own)
    except (sqlite3.Error, ValueError, TypeError, AttributeError):  # nexgen: allow reason="sampling nobody saved is left to Unsloth's own default"
        return ()
    found = []
    for name, field in UNSLOTH_SAMPLING.items():
        value = values.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            found.append((field, int(value) if field == "top_k" else value))
    return tuple(found)


def unsloth(model: str) -> Source:
    """The context saved for this model in Unsloth Studio's run settings."""
    database = unsloth_database()
    try:
        if not database.is_file():
            raise FileNotFoundError(database)
        key, row = _saved_row(database, model)
        field = "custom_context_length" if row.get("custom_context_length") else "max_seq_length"
        ctx = int(row[field])
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SourceError(t("Unsloth Studio has no readable saved settings for {model} in {path} ({error})",
                            model=model, path=database, error=type(exc).__name__)) from exc
    return Source(ctx=ctx, origin=f"{database} (app_settings.{UNSLOTH_SETTING}[{key}].{field})",
                  sampling=_unsloth_sampling(database, model))
