"""Facts about a model's server and the process behind it: does it answer, is it alive, end it.

One job: ask the operating system and the local port. It holds no state and takes no lock; `model_slot`
decides what to do with the answers. A process id outlives its process: one read from a file is ended only
through `kill_if_ours`, which checks that the id still belongs to what was started.
"""
from __future__ import annotations

import os
import signal
import subprocess
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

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


@contextmanager
def _windows_held(pid: int) -> Iterator[dict[str, str]]:
    """The identity of a running process, with a handle on it kept open: its id cannot be given away meanwhile."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    times = ctypes.POINTER(wintypes.FILETIME)
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE, times, times, times, times)
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    handle = kernel.OpenProcess(0x00100000 | 0x1000, False, int(pid))  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    found: dict[str, str] = {}
    try:
        if handle and kernel.WaitForSingleObject(handle, 0) == 0x102:  # WAIT_TIMEOUT: still running
            created, left, system, user = (wintypes.FILETIME() for _ in range(4))
            name, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            if (kernel.GetProcessTimes(handle, *(ctypes.byref(part) for part in (created, left, system, user)))
                    and kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))):
                found = {"created": str((created.dwHighDateTime << 32) | created.dwLowDateTime), "exe": name.value}
        yield found
    finally:
        if handle:
            kernel.CloseHandle(handle)


def _posix_identity(pid: int) -> dict[str, str]:
    """Linux reads `/proc`; a system without it (macOS) is asked through `ps`."""
    try:
        if Path("/proc/self/stat").exists():
            # The fields after the name, which may itself hold spaces and brackets: state first, start time 20th.
            fields = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
            boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
            exe = os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)")
            return {} if fields[0] == "Z" else {"created": f"{boot}:{fields[19]}", "exe": exe}
        asked = [subprocess.run(["ps", "-o", column, "-p", str(pid)], capture_output=True, encoding="utf-8", errors="replace", timeout=10,
                                stdin=subprocess.DEVNULL, check=True, env={**os.environ, "LC_ALL": "C"},
                                **no_window_kwargs()).stdout.strip() for column in ("lstart=", "comm=")]
        return {"created": asked[0], "exe": asked[1]} if all(asked) else {}
    except (OSError, IndexError, subprocess.SubprocessError):  # nexgen: allow reason="a process that cannot be read is not proven to be ours"
        return {}


@contextmanager
def _held(pid: int) -> Iterator[dict[str, str]]:
    if os.name == "nt":
        with _windows_held(pid) as found:
            yield found
    else:
        yield _posix_identity(pid)


def identity(pid: int) -> dict[str, str]:
    """When the running process with this id was created and which program it is; empty when unknown."""
    with _held(pid) as found:
        return found


def _same(found: dict[str, str], record: dict) -> bool:
    return bool(found) and found["created"] == record.get("created") and (
        os.path.normcase(found["exe"]) == os.path.normcase(str(record.get("exe", ""))))


def is_ours(record: dict) -> bool:
    """Whether the process of `record` is running and is still the one that was started."""
    return bool(record) and _same(identity(int(record["pid"])), record)


def kill_if_ours(pid: int, record: dict) -> bool:
    """End the tree only when the id is still the process of `record`; False, and nothing ended, otherwise."""
    with _held(pid) as found:
        ours = _same(found, record)
        if ours:
            kill_tree(pid)
        return ours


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
