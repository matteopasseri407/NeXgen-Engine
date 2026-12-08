"""Signs of life while a model starts: one line every half minute until it answers or gives up.

One job: a large model takes many minutes to load and its program may log nothing, so whoever waits is
told the time passed and what the program says on its health address. It runs beside the start (which
may be one long blocking call) and changes nothing about it.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from typing import Callable, Iterator

from nexgen_core.i18n import t

from .llama_cpp import PROBE_SECONDS
from .models_config import ModelSpec

PERIOD_SECONDS = 30.0


def reported(spec: ModelSpec) -> str:
    """The state the program gives on its health address, also in a refusal such as "loading" (503)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    code = 0
    try:
        try:
            reply = opener.open(spec.health, timeout=PROBE_SECONDS)
        except urllib.error.HTTPError as exc:
            reply, code = exc, exc.code
        with reply:
            said = json.loads(reply.read(100_000))
        state = said.get("status") or said.get("state")
    except (OSError, ValueError, AttributeError):  # nexgen: allow reason="a program with nothing to say yet is said to be silent below"
        state = None
    if isinstance(state, str) and state.strip():
        return state.strip()[:80]
    return f"HTTP {code}" if code else t("no answer yet")


@contextmanager
def heartbeat(spec: ModelSpec, say: Callable[[str], None] | None) -> Iterator[None]:
    """While the block runs, give `say` a line every `PERIOD_SECONDS`; with no `say`, do nothing."""
    if say is None:
        yield
        return
    done, began = threading.Event(), time.monotonic()

    def beat() -> None:
        while not done.wait(PERIOD_SECONDS):
            state = reported(spec)
            if not done.is_set():
                say(t("{name}: still starting after {seconds} seconds ({state})",
                      name=spec.name, seconds=int(time.monotonic() - began), state=state))

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join(timeout=PROBE_SECONDS * 2)
