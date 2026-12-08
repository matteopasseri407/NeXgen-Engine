"""Why a model of an engine cannot start here, said before anything running is stopped for it.

One job: name the problem a person can act on (program missing, model file missing, more memory than
the card has, port taken, out of memory in the server's log). Each answer is a code and a sentence; the
remedy of a code lives with the command that prints it. Models with their own start command are not
judged: only the person knows what their command needs.
"""
from __future__ import annotations

import shutil
import socket
from pathlib import Path

from nexgen_core import local_keys
from nexgen_core.i18n import t

from . import unsloth_engine, video_memory
from .models_config import ModelSpec

Problem = tuple[str, str]
#: What llama.cpp and its GPU backends print when the card (or the RAM) is too small.
_OUT_OF_MEMORY = ("out of memory", "failed to allocate", "unable to allocate", "outofdevicememory")


def missing(spec: ModelSpec) -> Problem | None:
    """What is absent or too small, or None when the server can be tried."""
    if not spec.engine:
        return None
    if shutil.which(spec.program) is None:
        return "program_missing", t("{name}: the program {program} was not found", name=spec.name, program=spec.program)
    if spec.source_problem:
        return "source_missing", spec.source_problem
    if spec.engine == unsloth_engine.ENGINE and not local_keys.value(spec.api_key_env):
        return "key_missing", t("{name}: no Unsloth API key here: run `nexgen secret set {variable}`",
                                name=spec.name, variable=spec.api_key_env)
    if spec.model_file and not Path(spec.model_file).is_file():
        return "model_file_missing", t("{name}: the model file {path} does not exist", name=spec.name, path=spec.model_file)
    if spec.vram_gb is not None:
        card = video_memory.card_size()
        if card is not None and spec.vram_gb > card:
            return "insufficient_memory", t(
                "{name} declares {need} GB of video memory and the card has {card} GB",
                name=spec.name, need=spec.vram_gb, card=card)
    return None


def listening(port: int) -> bool:
    """Whether something accepts connections on this port of this machine."""
    with socket.socket() as probe:
        probe.settimeout(1.0)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def port_taken(spec: ModelSpec) -> Problem | None:
    """Another program on the model's port: asked after the declared models to be stopped are down."""
    if not spec.engine or not listening(spec.port):
        return None
    if spec.engine == unsloth_engine.ENGINE and unsloth_engine.server_up(spec.port):
        return None  # its own server is up already: only the model has to be loaded
    return "port_busy", t("{name}: port {port} is already taken by another program", name=spec.name, port=spec.port)


def out_of_memory(log_tail: list[str]) -> bool:
    text = " ".join(log_tail).lower()
    return any(sign in text for sign in _OUT_OF_MEMORY)
