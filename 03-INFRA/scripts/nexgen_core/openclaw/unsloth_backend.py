"""Unsloth Studio as a third local backend: its URL, its optional key, its models.

One job: ask Studio which models it serves, exactly the way Ollama and llama.cpp
are asked, so nothing else in the engine has to know how Studio is reached.

Studio serves what a person fine-tunes on this machine over an
OpenAI-compatible `/v1/models` on loopback, running on `llama.cpp` and often
behind a Bearer key. The injected HTTP client carries no headers, so the keyed
path is a direct call here and nowhere else; without a key the caller's own
client is used, which is what keeps every test off `127.0.0.1:8888`.

A refused key, a stopped server and an HTTP error are all "no models": they are
answers to a capability probe, never a failure, and the key is never written
into a message, a log or a result.
"""
from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # a runtime import here would close the cycle: detect imports this module
    from nexgen_core.openclaw.detect import LocalModelInfo

#: Studio's own default address, and the engine's variable for it.
DEFAULT_UNSLOTH_URL = "http://127.0.0.1:8888"

#: The two names a person may already have exported; the engine's own comes first.
KEY_VARIABLES = ("NEXGEN_UNSLOTH_API_KEY", "UNSLOTH_API_KEY")


def unsloth_url(env: Mapping[str, str]) -> str:
    """Studio's URL, with the scheme and the trailing slash normalised like the others."""
    from nexgen_core.openclaw.detect import _base_url  # deferred: detect imports this module

    return _base_url(env.get("NEXGEN_UNSLOTH_URL"), DEFAULT_UNSLOTH_URL)


def unsloth_api_key(env: Mapping[str, str]) -> str:
    """The Bearer key the person exported, or "" when there is none."""
    for name in KEY_VARIABLES:
        value = str(env.get(name) or "").strip()
        if value:
            return value
    return ""


def _authorized_json(url: str, timeout: float, key: str) -> Any:
    """One GET carrying the Bearer key. The key lives in this request and nowhere else."""
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - loopback URL from configuration
            return json.loads(response.read().decode("utf-8", errors="replace"))
    except (OSError, ValueError):  # nexgen: allow reason="a refused key or a stopped Studio is an answer to a capability probe, and the caller reports the empty catalogue"
        return None


def openai_models(answer: Any, default_context: int | None = None) -> tuple[LocalModelInfo, ...]:
    """An OpenAI-compatible `data` list, keeping only the facts it reported.

    Shared with llama.cpp's own probe, which reports its context once for every
    model instead of per entry: `default_context` is that one value.
    """
    from nexgen_core.openclaw.detect import LocalModelInfo, _as_int  # deferred: detect imports this module

    data = answer.get("data") if isinstance(answer, dict) else None
    if not isinstance(data, list):
        return ()
    models: list[LocalModelInfo] = []
    for item in data:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        reported = _as_int(item.get("context_window")) or _as_int(item.get("max_seq_length"))
        models.append(LocalModelInfo(
            name=str(item["id"]),
            context_window=reported or default_context,
            vision=item.get("vision") is True,
            reasoning=item.get("reasoning") is True,
        ))
    return tuple(models)


def probe_unsloth(
    env: Mapping[str, str], probe: Callable[..., Any], timeout: float, *, is_default_probe: bool,
) -> tuple[LocalModelInfo, ...]:
    """The models Studio serves, or () when it is off, silent or refuses the key.

    With a key the call is made here, because the injected client carries no
    headers; without one it goes through `probe`, so a test that injects a
    client never opens a socket towards loopback Studio.
    """
    url = f"{unsloth_url(env)}/v1/models"
    key = unsloth_api_key(env)
    answer = _authorized_json(url, timeout, key) if is_default_probe and key else probe(url, timeout)
    return openai_models(answer)
