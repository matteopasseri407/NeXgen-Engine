"""Owner-only permissions for the machine key on Windows.

`os.chmod` on Windows only toggles the read-only attribute: a key created in a folder that inherits a writable
entry stays writable by that group. Here the DACL is rewritten with `icacls`: inheritance off, full control to the
current user, SYSTEM and Administrators only. Everything is a no-op elsewhere, never raises, and never reads the
file it restricts. A failed tightening is a warning: the key is already usable and is never rewritten because of it.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from nexgen_core.processes import no_window_kwargs

_ACE = re.compile(r"^(?P<principal>.+?):(?P<ace>(?:\([^)]*\))+)\s*$")
_ALLOWED = {"s-1-5-18", "nt authority\\system", "system", "s-1-5-32-544", "builtin\\administrators"}


def _run(cmd: list[str]) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, check=False, timeout=30, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="a program that cannot run is reported by the caller as an unreadable ACL"
        return None


def _key(name: str) -> str:
    return name.strip().lstrip("*").lower()


def _identity() -> tuple[str | None, str | None]:
    """(DOMAIN\\user, SID) of this process; the SID is what gets granted, because a name icacls cannot resolve
    would close the ACL with no grant for the owner at all."""
    domain, account = (os.environ.get("USERDOMAIN") or "").strip(), (os.environ.get("USERNAME") or "").strip()
    user = f"{domain}\\{account}" if domain and account else (account or None)
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "whoami.exe"
    proc = _run([str(exe), "/user", "/fo", "csv", "/nh"])
    match = re.search(r"(S-1-5-[\d-]+)", proc.stdout.decode(errors="replace")) if proc and proc.returncode == 0 else None
    return user, match.group(1) if match else None


def _entries(path: Path) -> list[tuple[str, list[str]]] | None:
    proc = _run(["icacls", str(path)])
    if proc is None or proc.returncode != 0:
        return None
    found: list[tuple[str, list[str]]] = []
    for index, raw in enumerate(proc.stdout.decode(errors="replace").splitlines()):
        line = raw.strip()
        if index == 0 and line.lower().startswith(str(path).lower()):
            line = line[len(str(path)):].strip()
        match = _ACE.match(line)
        if match:
            found.append((match.group("principal").strip(), [x.upper() for x in re.findall(r"\(([^)]*)\)", match.group("ace"))]))
    return found


def wide_entries(path: Path) -> list[tuple[str, bool]] | None:
    """ACEs that give the file to somebody else, as (principal, inherited); None when the ACL cannot be read."""
    entries = _entries(path)
    if entries is None:
        return None
    own = {_key(v) for v in _identity() if v}
    return [(name, "I" in tokens) for name, tokens in entries
            if "I" in tokens or (_key(name) not in own and _key(name) not in _ALLOWED)]


def problems(path: Path) -> list[str]:
    """What is wide on a key file or its folder, in words; empty outside Windows."""
    if os.name != "nt" or not path.exists():
        return []
    wide = wide_entries(path)
    if wide is None:
        return [f"cannot read the ACL of {path}"]
    return [f"{name} (inherited)" if inherited else name for name, inherited in wide]


def restrict(path: Path) -> list[str]:
    """Tighten `path` to its owner, SYSTEM and Administrators; returns what could not be done."""
    if os.name != "nt":
        return []
    if not path.exists():
        return [f"cannot restrict the ACL: {path} does not exist"]
    user, sid = _identity()
    principal = f"*{sid}" if sid else user
    if not principal:
        return [f"cannot restrict the ACL of {path}: the Windows user is unknown"]
    rights = "(OI)(CI)(F)" if path.is_dir() else "(F)"
    proc = _run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:{rights}",
                 f"*S-1-5-18:{rights}", f"*S-1-5-32-544:{rights}"])
    if proc is None or proc.returncode != 0:
        return [f"icacls failed on {path}"]
    own = {_key(v) for v in (user, sid) if v}
    if not any(_key(name) in own and "DENY" not in tokens for name, tokens in _entries(path) or []):
        return [f"{path}: the ACL is closed but the current user has no grant on it; "
                f"repair with: icacls \"{path}\" /grant \"{user or principal}\":{rights}"]
    for name, inherited in wide_entries(path) or []:
        if not inherited:
            _run(["icacls", str(path), "/remove:g", name])
    return []
