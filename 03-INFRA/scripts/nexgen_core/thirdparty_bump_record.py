"""Committing a bump and remembering what moved.

One job: after pins moved, commit exactly the two manifests (never push) and keep the short record the shell
lane reads to announce a bump once. `thirdparty_bump` re-exports every name here, so the beat, the update
command and the tests keep importing them from where they always did.
"""
from __future__ import annotations

import time
from pathlib import Path

from nexgen_core.files import atomic_write_text as _atomic_write
from nexgen_core.paths import mcp_manifest, skills_manifest

APPLIED_FILE_NAME = "third-party-applied.json"
APPLIED_KEEP_DAYS = 30


def _short_name(what: str) -> str:
    """Backward-compat wrapper: single implementation in nexgen_core.thirdparty_names."""
    from nexgen_core.thirdparty_names import short_name

    return short_name(what)


def _commit_manifests(vault_data: Path, raisable: list[dict], *, auto: bool = True) -> bool:
    """Commits exactly the two manifests, never pushes.

    The pin bump is mechanical and traceable; the message names the pins
    so it reads as one line in history. A failure here is harmless: the
    next guard cycle sweeps dirty infra files anyway.
    """
    from nexgen_core.git_ops import run_git as _run

    names = sorted({_short_name(item.get("what")) for item in raisable if item.get("what")})
    label = ", ".join(names)[:100]
    paths = [p for p in (skills_manifest(vault_data), mcp_manifest(vault_data)) if p.is_file()]
    try:
        # If the human already staged their own edits on these files, hands
        # off: the next guard cycle sweeps everything with its own message.
        staged = _run(vault_data, "diff", "--cached", "--name-only", "--",
                      *[str(p) for p in paths])
        if staged.returncode == 0 and staged.stdout.strip():
            return False
        # Pathspec-only commit: staged files the human prepared elsewhere
        # are never swept into this mechanical commit.
        if _run(vault_data, "add", "--", *[str(p) for p in paths]).returncode != 0:
            return False
        result = _run(vault_data, "commit", "-m", f"chore(pins): guardian {'auto-' if auto else ''}bump {label}",
                      "--", *[str(p) for p in paths])
        return result.returncode == 0
    except Exception:  # noqa: BLE001  # nexgen: allow reason="the commit is a courtesy: the next guard cycle sweeps dirty infra files with its own message"
        return False


def _record_applied(state_dir: Path, raisable: list[dict]) -> None:
    """Remembers what moved, so the shell lane can say it once and stop."""
    import json

    sidecar = Path(state_dir) / "nexgen" / APPLIED_FILE_NAME
    try:
        current = json.loads(sidecar.read_text(encoding="utf-8"))
        entries = current.get("applied") if isinstance(current, dict) else None
        entries = list(entries) if isinstance(entries, list) else []
    except (OSError, ValueError):  # nexgen: allow reason="no readable record means nothing was recorded yet"
        entries = []
    seen = {(str(e.get("what")), str(e.get("new"))) for e in entries if isinstance(e, dict)}
    now = time.time()
    for item in raisable:
        marker = (str(item.get("what")), str(item.get("upstream")))
        if marker in seen:
            continue
        seen.add(marker)
        entries.append({"what": item.get("what"), "new": item.get("upstream"), "at": now})
    cutoff = now - APPLIED_KEEP_DAYS * 86400

    def _at(entry: object) -> float:
        try:
            return float(entry.get("at", 0))  # type: ignore[union-attr]
        except (TypeError, ValueError):  # nexgen: allow reason="an entry with no usable time is treated as the oldest and pruned"
            return 0.0

    entries = [e for e in entries if isinstance(e, dict) and _at(e) > cutoff]
    try:
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(sidecar, json.dumps({"applied": entries}, indent=2) + "\n")
    except (OSError, ValueError):  # nexgen: allow reason="the record only lets the shell lane say it once; failing to write it must not undo a bump"
        pass
