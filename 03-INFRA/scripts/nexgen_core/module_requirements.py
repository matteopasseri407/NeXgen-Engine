"""Module requirement checks and health probes, split out of ``module_install``.

``module_install.py`` re-exports every name here so callers and tests keep
their existing import path.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.modules import ModuleDef
from nexgen_core.processes import no_window_kwargs

# Requirement kinds that make INSTALLING impossible, as opposed to those that
# only decide whether the module can RUN right now. Free VRAM, group
# membership and device permissions belong to the second group: a shim and a
# unit file are correct to write even while the GPU is busy or the user has
# not logged back in yet. Conflating the two would make installation depend on
# the weather.
BLOCKS_INSTALL = ("source", "binary")

# What a health command says about a failure, in the order we would rather hear
# it. Taking the last line instead hands back whatever the module logged last,
# which is usually a startup notice and never the reason.
_FAILURE_MARKERS = ("[FAIL]", "FAIL:", "ERROR", "Error:", "error:", "Traceback")


@dataclass(frozen=True)
class Unmet:
    """One requirement a module declared and the machine does not satisfy."""

    kind: str
    detail: str

    @property
    def blocks_install(self) -> bool:
        return self.kind in BLOCKS_INSTALL

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail}"


def _run(args: Sequence[str], timeout: int = 30) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            **no_window_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="command error returns None so callers report or handle it"
        return None


def _free_gpu_mb() -> int | None:
    """Free VRAM on the first GPU, or None when it cannot be determined."""
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None
    try:
        proc = subprocess.run(
            [nvidia_smi, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
            **no_window_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="nvidia-smi failure returns None so check_requirements reports undetermined"
        return None
    if proc.returncode != 0:
        return None
    first = proc.stdout.strip().splitlines()
    try:
        return int(first[0].strip()) if first else None
    except ValueError:  # nexgen: allow reason="unparseable nvidia-smi output returns None so check_requirements reports undetermined"
        return None


def _module_is_running(module: ModuleDef, home: Path | None = None) -> bool:
    """True when any unit this module provides is active right now."""
    if not module.provides.systemd_units:
        return False
    systemctl = shutil.which("systemctl")
    if not systemctl:
        return False
    names = [Path(rel).name for rel in module.provides.systemd_units]
    result = _run([systemctl, "--user", "is-active", *names])
    if result is None:
        return False
    return any(line.strip() == "active" for line in result.stdout.splitlines())


def check_requirements(module: ModuleDef, home: Path | None = None) -> list[Unmet]:
    """What the module asked for and did not get. Empty means ready.

    Reported rather than enforced: a module whose GPU is busy right now is not
    broken, and a machine that cannot answer about its GPU at all must not be
    told its module is fine either.
    """
    home_units = home  # only used to ask systemd whether the module is already up
    unmet: list[Unmet] = []

    for binary in module.requires.binaries:
        if not shutil.which(binary):
            unmet.append(Unmet("binary", f"{binary} not found on PATH"))

    for device in module.requires.devices:
        path = Path(os.path.expanduser(device))
        if not path.exists():
            unmet.append(Unmet("device", f"{device} does not exist"))
        elif not os.access(path, os.R_OK):
            unmet.append(Unmet("device", f"{device} is not readable"))

    if module.requires.groups:
        # The groups of THIS process, not of the user record: a fresh usermod
        # does not apply until the session is restarted, and reporting the
        # record would call a module ready while it still cannot open its
        # devices.
        try:
            import grp

            member_of = {grp.getgrgid(gid).gr_name for gid in os.getgroups()}
        except (ImportError, KeyError, OSError):
            member_of = set()
        for group in module.requires.groups:
            if group not in member_of:
                unmet.append(Unmet(
                    "group",
                    f"this session is not in group '{group}' "
                    f"(sudo usermod -aG {group} $USER, then log out and back in)",
                ))

    for raw in module.requires.paths:
        if not Path(os.path.expanduser(raw)).exists():
            unmet.append(Unmet("path", f"{raw} does not exist"))

    if module.requires.gpu_mb and not _module_is_running(module, home_units):
        # Skipped while the module's own units are up: its memory is exactly
        # what makes the GPU look full, and reporting "not runnable" about
        # something that is running is the kind of true-but-useless message
        # that makes a diagnostic worth ignoring.
        free = _free_gpu_mb()
        if free is None:
            unmet.append(Unmet("gpu", f"needs {module.requires.gpu_mb} MB but free VRAM cannot be determined"))
        elif free < module.requires.gpu_mb:
            unmet.append(Unmet("gpu", f"needs {module.requires.gpu_mb} MB, {free} MB free"))

    if module.source_path is not None and not module.source_path.is_dir():
        unmet.append(Unmet("source", f"{module.source} is not a directory"))

    return unmet


def _health_detail(output: str, fallback: str) -> str:
    lines = [line.strip() for line in (output or "").splitlines() if line.strip()]
    if not lines:
        return fallback
    for marker in _FAILURE_MARKERS:
        hits = [line for line in lines if marker in line]
        if hits:
            return hits[0][:200]
    return lines[-1][:200]


def run_health_check(module: ModuleDef, timeout: int = 60) -> tuple[bool | None, str]:
    """Ask the module to prove it works. (None, reason) when it cannot say.

    Called by the doctor, never by the guard: running module-supplied code on a
    timer is exactly what the declaration model exists to avoid. `shell=True`
    is intentional here: `module.health` comes from the vault-owned manifest
    (not the network), and the doctor is an explicit operator action.
    """
    if not module.health:
        return None, "no health command declared"
    cwd = module.source_path
    if cwd is not None and not cwd.is_dir():
        return None, f"source {cwd} does not exist"
    try:
        proc = subprocess.run(  # noqa: S602 - doctor-only, vault-owned manifest string
            module.health, shell=True, cwd=str(cwd) if cwd else None,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
            **no_window_kwargs(),
        )
    except subprocess.TimeoutExpired:
        return False, f"health command timed out after {timeout}s"
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"health command could not run: {exc}"
    if proc.returncode == 0:
        return True, _health_detail(proc.stdout, "healthy")
    return False, _health_detail(
        f"{proc.stdout}\n{proc.stderr}", f"exit {proc.returncode}"
    )
