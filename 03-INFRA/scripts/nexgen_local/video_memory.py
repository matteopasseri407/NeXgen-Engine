"""What the video card can take: the models that fit together and a start that would fight for it.

One job: answer "may these run at the same time?" and "may this one start now?". The first is yes
only when every model declares `vram_gb` and the card's size is known (declared as `gpu_vram_gb`,
else asked to `nvidia-smi`); anything unknown means one at a time, which is how a machine that
declares no memory has always worked. The second compares the memory `nvidia-smi` reports as used
with what the model needs, and asks whether a game the person named is running. A missing or
failing `nvidia-smi`, or an unreadable process list, never blocks: without NVIDIA's answer there is
no proof of a fight, and refusing would turn a missing program into a broken laptop.
"""
from __future__ import annotations

import csv
import os
import shutil
import subprocess
import time

from nexgen_core.processes import no_window_kwargs

from .models_config import ModelsConfigError, ModelSpec, card_vram

DETECT_SECONDS = 15
#: What a model needs when its entry does not say: a sizeable local model plus its context.
DEFAULT_NEED_GB = 8.0
#: How long a start waits for the sibling it just stopped to give its memory back.
MEMORY_WAIT_SECONDS = 10.0


def _ask(query: str) -> str | None:
    """What `nvidia-smi` prints for this query, or None when it is absent or fails."""
    program = shutil.which("nvidia-smi")
    if program is None:
        return None
    try:
        done = subprocess.run(
            [program, f"--query-gpu={query}", "--format=csv,noheader,nounits"], capture_output=True,
            stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", timeout=DETECT_SECONDS, check=True,
            **no_window_kwargs())
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="a card that cannot be asked is an unknown card"
        return None
    return done.stdout


def _detected() -> float | None:
    """The video memory `nvidia-smi` reports for this machine, all cards together, in GB."""
    output = _ask("memory.total")
    if output is None:
        return None
    try:
        total = sum(float(line) for line in output.split())
    except ValueError:  # nexgen: allow reason="a card that answers in another shape is an unknown card"
        return None
    return round(total / 1024, 2) or None


def memory_gb() -> tuple[float, float] | None:
    """Free and total video memory, all cards together, in GB; None when unknown."""
    output = _ask("memory.used,memory.total")
    if output is None:
        return None
    try:
        rows = [line.split(",") for line in output.splitlines() if line.strip()]
        used = sum(float(row[0]) for row in rows)
        total = sum(float(row[1]) for row in rows)
    except (ValueError, IndexError):  # nexgen: allow reason="a card that answers in another shape is an unknown card"
        return None
    return (round((total - used) / 1024, 2), round(total / 1024, 2)) if total else None


def free_gb() -> float | None:
    """The video memory no program is using now, all cards together, in GB; None when unknown."""
    memory = memory_gb()
    return memory[0] if memory else None


def card_size() -> float | None:
    """The memory the models may use: what the person declared, else what the card reports."""
    try:
        declared = card_vram()
    except ModelsConfigError:  # nexgen: allow reason="a broken declaration is reported by whoever loads the models"
        declared = None
    return declared or _detected()


def _image(name: str) -> str:
    """A program name as the process table and a declaration may write it: lowercase, no `.exe`."""
    base = name.strip().strip('"').replace("\\", "/").rsplit("/", 1)[-1].lower()
    return base[:-4] if base.endswith(".exe") else base


def _on_windows() -> bool:
    """Whether this is Windows; a test replaces this instead of the global `os.name`."""
    return os.name == "nt"


def _running_images() -> set[str] | None:
    """The programs running now, or None when this system will not say."""
    try:
        if _on_windows():
            done = subprocess.run(
                ["tasklist.exe", "/FO", "CSV", "/NH"], capture_output=True, stdin=subprocess.DEVNULL,
                encoding="utf-8", errors="replace", timeout=DETECT_SECONDS, check=True, **no_window_kwargs())
            names = [row[0] for row in csv.reader(done.stdout.splitlines()) if row]
        else:
            done = subprocess.run(
                ["ps", "-A", "-o", "comm="], capture_output=True, stdin=subprocess.DEVNULL,
                encoding="utf-8", errors="replace", timeout=DETECT_SECONDS, check=True, **no_window_kwargs())
            names = done.stdout.split()
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="an unreadable process list blocks nothing"
        return None
    return {_image(name) for name in names if name.strip()}


def game_running(names: tuple[str, ...] | list[str]) -> str | None:
    """The first of these programs found running, or None; an unreadable list blocks nothing."""
    wanted = [name for name in names if name.strip()]
    if not wanted:
        return None
    running = _running_images()
    if running is None:
        return None
    return next((name for name in wanted if _image(name) in running), None)


def wait_for_memory(need_gb: float, seconds: float | None = None) -> str | None:
    """Wait up to `seconds` for the card to free `need_gb`; None when it does, or the card cannot be asked.

    A sibling the gate just stopped takes a moment to return its memory, so the first look is not the
    answer. The free-memory rule applies only when the need fits the whole card: a default larger than the
    card would otherwise refuse every start on a small machine. The detail is for the gate's log, not for
    the person: the refusal itself is one short sentence."""
    deadline = time.monotonic() + (MEMORY_WAIT_SECONDS if seconds is None else seconds)
    while True:
        memory = memory_gb()
        if memory is None:
            return None
        free, total = memory
        if total < need_gb or free >= need_gb:
            return None
        reason = f"{free} GB free, {need_gb:g} GB needed"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return reason
        time.sleep(min(0.5, remaining))


def fits(specs: list[ModelSpec]) -> bool:
    """Whether these models may run together: all declare their memory and the sum fits the card."""
    if len(specs) < 2:
        return True
    if any(spec.vram_gb is None for spec in specs) or len({spec.port for spec in specs}) < len(specs):
        return False
    card = card_size()
    return card is not None and sum(spec.vram_gb or 0 for spec in specs) <= card


def alongside(wanted: ModelSpec, running: list[ModelSpec]) -> list[ModelSpec]:
    """The running models that may stay up when `wanted` is added, in declaration order."""
    kept: list[ModelSpec] = []
    for other in running:
        if other.name != wanted.name and fits([wanted, *kept, other]):
            kept.append(other)
    return kept
