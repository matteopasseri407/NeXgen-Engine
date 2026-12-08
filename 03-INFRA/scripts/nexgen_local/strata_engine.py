"""A model served by Strata: what an `engine: strata` declaration means.

One job: turn its fields into the two commands Strata takes (`runtime start` and `runtime stop` of a
saved profile) and say whether the server on a port is Strata serving that model. The context, the port
and the model name are the profile's own (`own_config`); a declared one is only compared with them. `runtime start`
leaves a background service behind and returns, so its process is not the server. Nothing here ever
asks Strata to configure a client (`strata connect`): only the engine writes the CLIs' files.
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Any

from nexgen_core.i18n import t

from .llama_cpp import PROBE_SECONDS, text, whole

ENGINE = "strata"
DEFAULT_PROGRAM = "strata"
DEFAULT_PORT = 8080
#: A large model takes minutes to load; `runtime stop` drains the requests in flight first.
DEFAULT_START_TIMEOUT = 900
STOP_SECONDS = 360
KEYS = frozenset({"name", "engine", "program", "profile", "model", "port", "ctx", "vram_gb", "note", "start_timeout_seconds", "api_key_env", "chat", "bot", "aliases"})


def fields(row: dict) -> dict[str, Any]:
    """The checked fields of one Strata entry, or `ValueError` naming the first wrong one."""
    unknown = sorted(set(row) - KEYS)
    if unknown:
        raise ValueError(t("unknown fields: {fields}", fields=", ".join(map(str, unknown))))
    profile = text(row, "profile")
    if not profile:
        raise ValueError(t("`profile` is required: `strata profile list` shows the saved ones"))
    key = text(row, "api_key_env")
    if key and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        raise ValueError(t("`api_key_env` is the NAME of an environment variable, never the key itself"))
    return {
        "api_key_env": key, "engine": ENGINE, "program": text(row, "program", DEFAULT_PROGRAM) or DEFAULT_PROGRAM, "profile": profile,
        "port": whole(row, "port", 1, 65535), "served_model": text(row, "model"), "ctx": whole(row, "ctx", 128, 4_000_000),
    }


def commands(spec: dict[str, Any], start_timeout: int) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The start and stop commands of the profile."""
    runtime = (spec["program"], "runtime")
    return ((*runtime, "start", "--profile", spec["profile"], "--wait", str(start_timeout), "--json"),
            (*runtime, "stop", "--profile", spec["profile"], "--json"))


def serves(port: int, model: str) -> bool:
    """Whether Strata answers on this port, with `model` loaded when the declaration names it.

    `/health` needs no key, and says who answers: a llama-server on the same port is not Strata."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/health", timeout=PROBE_SECONDS) as reply:
            health = json.loads(reply.read(100_000))
        return health.get("service") == "strata" and model in ("", health.get("model"))
    except (OSError, ValueError, AttributeError):  # nexgen: allow reason="a port that does not say it is Strata is not serving it"
        return False
