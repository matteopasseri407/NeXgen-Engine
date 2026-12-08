"""Which declared models fit in the video card together.

One job: answer "may these run at the same time?". Only when every one of them declares `vram_gb` and
the card's size is known (declared as `gpu_vram_gb`, else asked to `nvidia-smi`) and the sum fits.
Anything unknown means one at a time, which is how a machine that declares no memory has always worked;
such a machine never has its card asked about.
"""
from __future__ import annotations

import shutil
import subprocess

from nexgen_core.processes import no_window_kwargs

from .models_config import ModelsConfigError, ModelSpec, card_vram

DETECT_SECONDS = 15


def _detected() -> float | None:
    """The video memory `nvidia-smi` reports for this machine, all cards together, in GB."""
    program = shutil.which("nvidia-smi")
    if program is None:
        return None
    try:
        done = subprocess.run(
            [program, "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
            stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", timeout=DETECT_SECONDS, check=True, **no_window_kwargs())
        total = sum(float(line) for line in done.stdout.split())
    except (OSError, ValueError, subprocess.SubprocessError):  # nexgen: allow reason="a card that cannot be asked is an unknown card: one model at a time"
        return None
    return round(total / 1024, 2) or None


def card_size() -> float | None:
    """The memory the models may use: what the person declared, else what the card reports."""
    try:
        declared = card_vram()
    except ModelsConfigError:  # nexgen: allow reason="a broken declaration is reported by whoever loads the models"
        declared = None
    return declared or _detected()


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
