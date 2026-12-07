"""A model served by its own llama.cpp `llama-server`: what its declaration means.

One job: turn the fields of an `engine: llama.cpp` entry into the command that starts the server, the
local addresses it answers on and the question that tells whether the server on a port is serving THAT
model. It knows nothing about the lock or the state files, and `models_config` owns the error type, so a
wrong field raises `ValueError` here.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

from nexgen_core.i18n import t

ENGINE = "llama.cpp"
DEFAULT_PROGRAM = "llama-server"
PROVIDER_PREFIX = "nexgen-local-"
#: The sampling values a declaration may set, with the `llama-server` option each one becomes.
SAMPLING = {
    "temperature": "--temp", "top_p": "--top-p", "top_k": "--top-k", "min_p": "--min-p",
    "repeat_penalty": "--repeat-penalty", "presence_penalty": "--presence-penalty",
}
KEYS = frozenset({
    "name", "engine", "program", "model", "port", "ctx", "gpu_layers", "vram_gb", "preset", "sampling",
    "args", "note", "start_timeout_seconds",
})
PROBE_SECONDS = 2.0


def provider_id(name: str) -> str:
    """The name the CLIs know this model's server by."""
    return f"{PROVIDER_PREFIX}{name}"


def base_url(port: int) -> str:
    """The OpenAI-compatible address of the server, on this machine only."""
    return f"http://127.0.0.1:{port}/v1"


def whole(row: dict, key: str, low: int, high: int) -> int | None:
    value = row.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(t("`{field}` must be a whole number from {low} to {high}", field=key, low=low, high=high))
    return value


def _sampling(value: Any) -> tuple[tuple[str, float], ...]:
    if value is None:
        return ()
    numbers = isinstance(value, dict) and all(
        key in SAMPLING and isinstance(v, (int, float)) and not isinstance(v, bool) for key, v in value.items())
    if not numbers:
        raise ValueError(t("`sampling` must give numbers for: {names}", names=", ".join(SAMPLING)))
    return tuple((key, value[key]) for key in SAMPLING if key in value)


def text(row: dict, key: str, default: str = "") -> str:
    value = row.get(key, default)
    if not isinstance(value, str):
        raise ValueError(t("`{field}` must be text", field=key))
    return os.path.expanduser(value.strip())


def fields(row: dict) -> dict[str, Any]:
    """The checked fields of one llama.cpp entry, or `ValueError` naming the first wrong one."""
    unknown = sorted(set(row) - KEYS)
    if unknown:
        raise ValueError(t("unknown fields: {fields}", fields=", ".join(map(str, unknown))))
    if row.get("engine") != ENGINE:
        raise ValueError(t("`engine` must be {engine}", engine="llama.cpp, strata, unsloth"))
    port = whole(row, "port", 1, 65535)
    model = text(row, "model")
    if port is None or not model:
        raise ValueError(t("`model` (the GGUF file) and `port` are required"))
    args = row.get("args", [])
    if not isinstance(args, list) or not all(isinstance(item, str) and item for item in args):
        raise ValueError(t("`args` must be a list of arguments, not a single string"))
    return {
        "engine": ENGINE, "program": text(row, "program", DEFAULT_PROGRAM) or DEFAULT_PROGRAM,
        "model_file": model, "served_model": str(row.get("name")), "port": port, "ctx": whole(row, "ctx", 128, 4_000_000),
        "gpu_layers": whole(row, "gpu_layers", 0, 10_000), "preset": text(row, "preset"),
        "sampling": _sampling(row.get("sampling")), "args": tuple(args),
    }


def argv(name: str, spec: dict[str, Any]) -> tuple[str, ...]:
    """The command that starts the server: this machine only, the model known by its declared name."""
    command = [spec["program"], "-m", spec["model_file"], "--host", "127.0.0.1",
               "--port", str(spec["port"]), "--alias", name]
    if spec["ctx"] is not None:
        command += ["-c", str(spec["ctx"])]
    if spec["gpu_layers"] is not None:
        command += ["-ngl", str(spec["gpu_layers"])]
    for key, value in spec["sampling"]:
        command += [SAMPLING[key], str(value)]
    return tuple(command) + spec["args"]


def serves(port: int, name: str) -> bool:
    """Whether the server on this port lists `name` among its models (another model there is not this one)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{base_url(port)}/models", timeout=PROBE_SECONDS) as reply:
            listed = json.loads(reply.read(1_000_000))["data"]
        return any(name == row.get("id") or name in (row.get("aliases") or []) for row in listed)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # nexgen: allow reason="a port that does not list the model is not serving it"
        return False
