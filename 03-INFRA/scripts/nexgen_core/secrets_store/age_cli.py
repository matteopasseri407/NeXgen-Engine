"""The `age` program, and nothing else about encryption: the engine adds no cryptography library of its own."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs


class SecretsError(NexgenError):
    """The store could not do what was asked. `remedy` is the command or step that fixes it."""

    def __init__(self, message: str, remedy: str = "") -> None:
        super().__init__(message)
        self.remedy = remedy


def available() -> bool:
    return bool(shutil.which("age") and shutil.which("age-keygen"))


def require() -> None:
    if not available():
        raise SecretsError(
            t("The 'age' program is not installed, and the store is encrypted with it."),
            t("Install 'age' (apt install age, brew install age, winget install FiloSottile.age), then ask again."),
        )


def _run(cmd: list[str], data: bytes | None = None) -> bytes:
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, check=False, timeout=60, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise SecretsError(t("'{program}' could not run ({error}).", program=cmd[0], error=type(exc).__name__)) from exc
    if proc.returncode != 0:
        raise SecretsError(t("'{program}' failed (exit {code}).", program=cmd[0], code=proc.returncode))
    return proc.stdout


def keygen(identity: Path) -> None:
    _run(["age-keygen", "-o", str(identity)])


def encrypt(data: bytes, recipients: list[str]) -> bytes:
    cmd = ["age", "--encrypt"]
    for recipient in recipients:
        cmd += ["-r", recipient]
    return _run(cmd + ["-o", "-"], data)


def decrypt(data: bytes, identity: Path) -> bytes:
    return _run(["age", "--decrypt", "-i", str(identity)], data)
