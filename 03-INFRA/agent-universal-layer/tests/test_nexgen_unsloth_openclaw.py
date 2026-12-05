"""Unsloth Studio is a third local backend, next to Ollama and llama.cpp.

Studio serves the models a person fine-tunes on this machine over an
OpenAI-compatible `/v1/models` on loopback, optionally behind a Bearer key. It
must appear in the snapshot and in the generated provider blocks without
removing either existing backend and without ever opening a socket from a test
that injects its own HTTP client.

The one real socket in this file is deliberate: it is how the Bearer path is
proven to send the header at all, since the injected client cannot carry one.
"""
from __future__ import annotations

import json
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.openclaw import background  # noqa: E402 - path shim first
from nexgen_core.openclaw.detect import (  # noqa: E402
    Detection, Installation, LocalModelInfo, LocalModels, Login, _detect_local,
)
from nexgen_core.openclaw.local_models import local_models, provider_blocks  # noqa: E402
from nexgen_core.openclaw.profile import Choices, build_config  # noqa: E402
from nexgen_core.openclaw.unsloth_backend import (  # noqa: E402
    DEFAULT_UNSLOTH_URL, probe_unsloth, unsloth_api_key, unsloth_url,
)

STUDIO_TOKEN = "sk-studio-test-token-not-a-real-key"


def _three_backends(url: str, timeout: float, data=None):
    """A fake machine: Ollama answers, llama.cpp is silent, Studio has one model."""
    if url.startswith("http://127.0.0.1:8888"):
        return {"data": [
            {"id": "Qwen3-8B", "context_window": 8192, "vision": True},
            {"id": "gemma-3-4b", "max_seq_length": 4096, "reasoning": True, "vision": "yes"},
        ]}
    if url.endswith("/api/tags"):
        return {"models": [{"name": "qwen3:8b"}]}
    if url.endswith("/api/show"):
        return {"model_info": {"llama.context_length": 4096}, "capabilities": ["completion"]}
    return None


# ------------------------------------------------------------ detection


def test_a_studio_backend_joins_the_snapshot():
    found = _detect_local({"NEXGEN_UNSLOTH_URL": "http://127.0.0.1:8888"}, _three_backends)

    assert [model.name for model in found.unsloth] == ["Qwen3-8B", "gemma-3-4b"]
    assert found.unsloth_names == ("Qwen3-8B", "gemma-3-4b")
    assert found.unsloth[0].context_window == 8192 and found.unsloth[0].vision is True
    assert found.unsloth[1].context_window == 4096 and found.unsloth[1].reasoning is True
    # A string is not a boolean: only a real `vision: true` claims vision.
    assert found.unsloth[1].vision is False
    assert found.unsloth_url == "http://127.0.0.1:8888"
    assert found.available is True


def test_a_silent_studio_does_not_take_the_other_backends_down():
    def studio_is_off(url: str, timeout: float, data=None):
        return None if url.startswith("http://127.0.0.1:8888") else _three_backends(url, timeout, data)

    found = _detect_local({}, studio_is_off)

    assert found.unsloth == ()
    assert [model.name for model in found.ollama] == ["qwen3:8b"]
    assert found.available is True


def test_the_url_and_the_key_come_from_their_own_variables():
    assert unsloth_url({}) == DEFAULT_UNSLOTH_URL
    assert unsloth_url({"NEXGEN_UNSLOTH_URL": "127.0.0.1:9999/"}) == "http://127.0.0.1:9999"
    assert unsloth_api_key({}) == ""
    assert unsloth_api_key({"UNSLOTH_API_KEY": "  from-studio  "}) == "from-studio"
    assert unsloth_api_key({"NEXGEN_UNSLOTH_API_KEY": "from-engine"}) == "from-engine"


# ------------------------------------------------------------ the Bearer path


@contextmanager
def _studio(status: int, answer: dict):
    """A real loopback Studio that records the headers it was handed."""
    seen: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            seen.append({"path": self.path, "authorization": self.headers.get("Authorization")})
            payload = json.dumps(answer).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if status == 200:
                self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_the_bearer_key_reaches_studio_and_its_models_come_back():
    def injected_probe(url: str, timeout: float, data=None):
        raise AssertionError("the default probe with a key talks to Studio directly")

    with _studio(200, {"data": [{"id": "Qwen3-32B", "context_window": 32768}]}) as (url, seen):
        env = {"NEXGEN_UNSLOTH_URL": url, "NEXGEN_UNSLOTH_API_KEY": STUDIO_TOKEN}
        found = probe_unsloth(env, injected_probe, 1.5, is_default_probe=True)

    assert seen == [{"path": "/v1/models", "authorization": f"Bearer {STUDIO_TOKEN}"}]
    assert [model.name for model in found] == ["Qwen3-32B"]
    assert found[0].context_window == 32768


def test_a_refused_key_is_an_empty_catalogue_and_never_comes_back_in_it():
    with _studio(401, {"error": "unauthorized"}) as (url, seen):
        env = {"NEXGEN_UNSLOTH_URL": url, "NEXGEN_UNSLOTH_API_KEY": STUDIO_TOKEN}
        found = probe_unsloth(env, lambda *a, **k: None, 1.5, is_default_probe=True)

    assert seen and seen[0]["authorization"] == f"Bearer {STUDIO_TOKEN}"
    assert found == ()
    assert STUDIO_TOKEN not in repr(found)


# ------------------------------------------------------------ the generated blocks


def machine(unsloth: tuple[LocalModelInfo, ...]) -> Detection:
    return Detection(
        openclaw=Installation(installed=True, version="2026.10.6"),
        claude=Login(binary=False),
        codex=Login(binary=False),
        opencode_go=False,
        local=LocalModels(ollama=(LocalModelInfo(name="qwen3:8b"),), unsloth=unsloth),
        n8n=False,
    )


def test_studio_models_are_generated_as_a_local_openai_provider():
    detected = machine((LocalModelInfo(name="Qwen3-8B", context_window=8192),))

    models = local_models(detected)
    blocks = provider_blocks(models, None)

    studio = [model for model in models if model.provider == "unsloth"]
    assert [model.ref for model in studio] == ["unsloth/Qwen3-8B"]
    block = blocks["unsloth"]
    assert block["baseUrl"] == f"{DEFAULT_UNSLOTH_URL}/v1"
    assert block["api"] == "openai-completions"
    assert block["request"] == {"allowPrivateNetwork": True}
    entry = block["models"][0]
    assert entry["contextWindow"] == 8192
    assert entry["compat"]["toolSchemaProfile"] == "llamacpp"
    assert background.is_local("unsloth/Qwen3-8B") is True


def test_the_picker_and_the_cage_see_the_studio_models():
    """A provider block nobody may select from, or cage, is a block half written."""
    detected = machine((LocalModelInfo(name="Qwen3-8B", context_window=8192),))

    config = build_config(detected, Choices(), None)

    assert "unsloth/*" in config["agents"]["defaults"]["modelPolicy"]["allow"]
    assert config["tools"]["byProvider"]["unsloth/Qwen3-8B"]["deny"]


def test_an_existing_studio_block_keeps_what_the_person_wrote():
    detected = machine((LocalModelInfo(name="Qwen3-8B"),))
    current = {"models": {"providers": {"unsloth": {
        "baseUrl": "http://127.0.0.1:9999/v1",
        "models": [{"id": "Qwen3-8B", "name": "Il mio modello"}],
    }}}}

    blocks = provider_blocks(local_models(detected), current)

    entry = blocks["unsloth"]["models"][0]
    assert entry["name"] == "Il mio modello"


def test_a_snapshot_without_studio_is_unchanged():
    local = LocalModels()

    assert local.unsloth == () and local.unsloth_names == ()
    assert local.unsloth_url == DEFAULT_UNSLOTH_URL
    assert local.available is False
