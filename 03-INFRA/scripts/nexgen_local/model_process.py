"""Facts about a model's server and the process behind it: does it answer, is it alive, end it.

One job: ask the operating system and the local port. It holds no state and takes no lock; `model_slot`
decides what to do with the answers.
"""
from __future__ import annotations

import os
import signal
import subprocess
import urllib.error
import urllib.request
from typing import Any

from nexgen_core.processes import no_window_kwargs

from . import llama_cpp, strata_engine, unsloth_engine
from .models_config import ModelSpec

PROBE_SECONDS = 2.0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def probe(spec: ModelSpec) -> bool:
    """Whether the model's health address answers with a success, within a short limit.

    For a model of an engine the server must also be that engine serving it: two may share a port in turn."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(spec.health, timeout=PROBE_SECONDS) as reply:
            healthy = 200 <= reply.status < 300
    except (OSError, ValueError):  # nexgen: allow reason="a server that does not answer is the fact being asked for"
        return False
    if not healthy or not spec.engine:
        return healthy
    if spec.engine == strata_engine.ENGINE:
        return strata_engine.serves(spec.port, spec.served_model)
    if spec.engine == unsloth_engine.ENGINE:
        return unsloth_engine.serves(spec.port, spec.served_model, spec.api_key_env)
    return llama_cpp.serves(spec.port, spec.name)


def pid_alive(pid: int) -> bool:
    """Whether a process with this id exists (reaping it first if it is our own finished child)."""
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:  # nexgen: allow reason="not our child: it is checked with a signal next"
        pass
    try:
        os.kill(pid, 0)
    except OSError:  # nexgen: allow reason="no such process is the answer"
        return False
    return True


def kill_tree(pid: int) -> None:
    """End a process this module started, with the children it started in turn."""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill.exe", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False, **no_window_kwargs(),
            )
        except subprocess.TimeoutExpired:  # nexgen: allow reason="whether it worked is judged by whether the model still answers"
            pass
        return
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:  # nexgen: allow reason="a group already gone is what was wanted"
        pass
