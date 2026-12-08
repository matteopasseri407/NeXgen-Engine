"""A model served by Unsloth Studio: what an `engine: unsloth` declaration means.

One job: drive Unsloth's own program and API. Its server is `unsloth studio --api-only`; the model is
loaded with `use_saved_settings`, so Unsloth applies the settings the person saved in Studio and nothing
is restated here; unloading frees the card. `unsloth studio run` is not used: it ignores those settings.
`unsloth studio stop` is not used either: it ends every Studio server, the person's open app included.
The API asks for a key, which the person creates in Studio; only the NAME of its variable is declared.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from nexgen_core.i18n import t

from .llama_cpp import PROBE_SECONDS, text, whole

ENGINE = "unsloth"
DEFAULT_PROGRAM = "unsloth"
DEFAULT_PORT = 8888
DEFAULT_KEY_ENV = "UNSLOTH_API_KEY"
DEFAULT_START_TIMEOUT = 900
UNLOAD_SECONDS = 60
#: What `/api/health` answers with, no key needed.
SERVICE = "Unsloth UI Backend"
KEYS = frozenset({"name", "engine", "program", "model", "port", "ctx", "vram_gb", "note", "start_timeout_seconds", "api_key_env", "chat", "bot", "aliases"})


def fields(row: dict) -> dict[str, Any]:
    """The checked fields of one Unsloth entry, or `ValueError` naming the first wrong one."""
    unknown = sorted(set(row) - KEYS)
    if unknown:
        raise ValueError(t("unknown fields: {fields}", fields=", ".join(map(str, unknown))))
    model = text(row, "model")
    if not model:
        raise ValueError(t("`model` is required: the repository and quant as Unsloth Studio lists them, `repo:QUANT`"))
    key = text(row, "api_key_env", DEFAULT_KEY_ENV) or DEFAULT_KEY_ENV
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
        raise ValueError(t("`api_key_env` is the NAME of an environment variable, never the key itself"))
    return {
        "api_key_env": key, "engine": ENGINE, "program": text(row, "program", DEFAULT_PROGRAM) or DEFAULT_PROGRAM,
        "served_model": model, "port": whole(row, "port", 1, 65535), "ctx": whole(row, "ctx", 128, 4_000_000),
    }


def server_command(program: str, port: int) -> tuple[str, ...]:
    return (program, "studio", "--api-only", "--silent", "--port", str(port))


def _call(port: int, path: str, *, key_env: str = "", body: dict | None = None, seconds: float = PROBE_SECONDS) -> Any:
    """One request to the Studio server of this machine; the key travels only in its header."""
    headers = {"Content-Type": "application/json"}
    from nexgen_core import local_keys  # here: it reads the declaration, which imports this module

    key = local_keys.value(key_env)
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", headers=headers, data=None if body is None else json.dumps(body).encode())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=seconds) as reply:
        return json.loads(reply.read(1_000_000))


def server_up(port: int) -> bool:
    try:
        return _call(port, "/api/health").get("service") == SERVICE
    except (OSError, ValueError, AttributeError):  # nexgen: allow reason="a port that does not say it is Unsloth is not its server"
        return False


def _loaded_status(port: int, model: str, key_env: str) -> dict | None:
    """The server's status when it has `model` loaded, else None."""
    repo, _, quant = model.partition(":")
    try:
        status = _call(port, "/api/inference/status", key_env=key_env)
        names = [status.get("active_model"), status.get("model_identifier"),
                 *(status.get("loaded") or []), *(status.get("serving_checkpoints") or [])]
        active_quant = status.get("gguf_variant")
    except (OSError, ValueError, AttributeError, TypeError):  # nexgen: allow reason="a server that cannot be asked is not known to hold the model"
        return None
    if not any(isinstance(name, str) and name.casefold() == repo.casefold() for name in names):
        return None
    if quant and active_quant and str(active_quant).casefold() != quant.casefold():
        return None
    return status


def serves(port: int, model: str, key_env: str) -> bool:
    return server_up(port) and _loaded_status(port, model, key_env) is not None


def _load(port: int, model: str, key_env: str, seconds: float) -> None:
    """Ask Studio to load the model with the settings saved for it."""
    repo, _, quant = model.partition(":")
    body: dict[str, Any] = {"model_path": repo, "use_saved_settings": True}
    if quant:
        body["gguf_variant"] = quant
    try:
        reply = _call(port, "/api/inference/load", key_env=key_env, body=body, seconds=seconds)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(t("Unsloth refused the load (HTTP {code})", code=exc.code)) from exc
    # A slow load is answered 200 early, so a late failure comes inside the body.
    problem = reply.get("detail") or reply.get("error") if isinstance(reply, dict) else None
    if problem:
        raise RuntimeError(str(problem)[:300])


def bring_up(port: int, model: str, key_env: str, seconds: float, start_server: Callable[[], subprocess.Popen]) -> None:
    """Start the server when none answers, then load the model; `RuntimeError` or `OSError` when it cannot."""
    deadline = time.monotonic() + seconds
    if not server_up(port):
        process = start_server()
        while not server_up(port):
            if process.poll() is not None:
                raise RuntimeError(t("The Unsloth server exited with code {code}", code=process.returncode))
            if time.monotonic() >= deadline:
                raise RuntimeError(t("The Unsloth server did not answer within {seconds} seconds", seconds=int(seconds)))
            time.sleep(0.25)
    _load(port, model, key_env, max(1.0, deadline - time.monotonic()))


def unload(port: int, model: str, key_env: str) -> None:
    """Free the card, when the server holds this model."""
    status = _loaded_status(port, model, key_env)
    if status is None:
        return
    identifier = status.get("model_identifier") or model.partition(":")[0]
    _call(port, "/api/inference/unload", key_env=key_env, body={"model_path": identifier}, seconds=UNLOAD_SECONDS)
