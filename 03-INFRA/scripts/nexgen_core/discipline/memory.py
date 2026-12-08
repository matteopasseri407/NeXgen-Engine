"""Memory of the green proofs, so a commit already proven is not run again.

Only the expensive proof (a fix's tests, after and before) is remembered; every other rule is
judged again on every push. Only green is ever stored, so a refusal cannot turn into a pass.
An entry answers for one exact question: these two trees, these tests, this command, these gate
rules, this Python and its packages. Anything unreadable, older than MAX_AGE_DAYS or not fully
known is no answer, and the tests run again. `NEXGEN_GATE_MEMORY=0` turns it off.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import platform
import sys
import time
from importlib import metadata
from pathlib import Path

from ..files import atomic_write_text
from ..paths import resolve_state_dir
from .gitutil import git

MAX_AGE_DAYS = 30
#: The gate's own source: any change to it is a new version of the rules.
PACKAGE = Path(__file__).resolve().parent


def _digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode("utf-8", errors="replace")).hexdigest()


def _folder() -> Path:
    explicit = os.environ.get("NEXGEN_GATE_MEMORY_DIR")
    return Path(explicit) if explicit else resolve_state_dir() / "nexgen-gate-memory"


def rules_fingerprint() -> str:
    return _digest(*(f"{p.name}\n{p.read_text(encoding='utf-8')}" for p in sorted(PACKAGE.glob("*.py"))))


@functools.cache
def _packages() -> str:
    return _digest(*sorted(f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions()))


def _environment() -> str:
    """What outside the two trees can change what a test run says."""
    variables = sorted(f"{k}={v}" for k, v in os.environ.items() if k.startswith("PYTEST_") or k == "PYTHONPATH")
    return _digest(sys.executable, sys.version, platform.platform(), _packages(), *variables)


def proof_key(root: Path, commit: str, tests: list[str], command: str) -> dict | None:
    """The question a stored green answers, or None when it cannot be pinned down.

    A command that is not run by this interpreter has an environment the engine cannot see,
    so its proofs are never remembered.
    """
    if os.environ.get("NEXGEN_GATE_MEMORY") == "0" or command.split()[0] not in ("python", "python3"):
        return None
    after, before = git(root, "rev-parse", f"{commit}^{{tree}}", f"{commit}^^{{tree}}").split()
    return {"after": after, "before": before, "tests": tests, "command": command,
            "rules": rules_fingerprint(), "environment": _environment()}


def _entry(key: dict) -> Path:
    return _folder() / f"{_digest(json.dumps(key, sort_keys=True))}.json"


def remembers(key: dict) -> bool:
    try:
        stored = json.loads(_entry(key).read_text(encoding="utf-8"))
        age = time.time() - stored["saved"]
        return stored["verdict"] == "green" and stored["key"] == key and 0 <= age <= MAX_AGE_DAYS * 86400
    except (OSError, ValueError, KeyError, TypeError):  # nexgen: allow reason="no readable entry: the tests run again"
        return False


def remember(key: dict) -> None:
    path = _entry(key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps({"verdict": "green", "saved": time.time(), "key": key}))
    except OSError as err:
        print(f"gate: this verdict was not remembered ({err}); the tests will run again next time", file=sys.stderr)
