"""The optional night pass: agent CLIs first, then the Orca server, then a Dreaming proposal.

One job: run the three duties in that order, keep one record of the attempt, and leave a
readable answer for `nexgen nightly status` and the doctor. Off unless a person turns it on;
`--check` looks without moving anything, and Dreaming always runs in proposal mode.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from nexgen_core import agent_cli_update, orca_server_update
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home, resolve_state_dir, resolve_vault_data

STATE_FILE = "nightly.json"
ORDER = ("cli", "orca", "dream")
FAILED_STEP = {"rolled_back", "broken", "error"}


def state_path(home: Path | None = None, state_dir: Path | None = None) -> Path:
    return resolve_state_dir(resolve_home(home), override=state_dir) / STATE_FILE


def read(home: Path | None = None, state_dir: Path | None = None) -> dict:
    """The record this machine keeps: the opt-in flag and the last attempt; empty when unreadable."""
    try:
        data = json.loads(state_path(home, state_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no record is the ordinary first run, not a failure"
        return {}
    return data if isinstance(data, dict) else {}


def write(record: dict, home: Path | None = None, state_dir: Path | None = None) -> None:
    atomic_write_text(state_path(home, state_dir), json.dumps(record, indent=1, sort_keys=True) + "\n")


def set_enabled(enabled: bool, home: Path | None = None, state_dir: Path | None = None) -> dict:
    """Remember the person's choice without losing the last attempt."""
    record = read(home, state_dir)
    record["enabled"] = bool(enabled)
    write(record, home, state_dir)
    return record


def status(home: Path | None = None, state_dir: Path | None = None) -> dict:
    record = read(home, state_dir)
    return {"enabled": bool(record.get("enabled")), "last": record.get("last")}


def _run_dream(*, check: bool, home: Path, state_dir: Path, vault: Path) -> dict:
    """Dreaming in proposal mode, or its model-free look. A model that is not configured is not a failure."""
    from nexgen_core.vault import dream, dream_diary
    from nexgen_core.vault.dream_config import load

    try:
        config = load(vault)
    except Exception as exc:  # noqa: BLE001 - a configuration that cannot be read is this step's answer
        return {"status": "error", "why": str(exc)}
    if not config.model_command:
        return {"status": "disabled", "why": t("Dreaming has no model command configured")}
    base = state_dir / "dreaming"
    if check:
        code = dream.check(vault=vault, home=home, base_state=base, config=config, output=lambda _line: None)
        return {"status": "would_propose" if code == 0 else "nothing"}
    code = dream.run(vault=vault, home=home, base_state=base, config=config, mode="proponi",
                     output=lambda _line: None)
    diary = dream_diary.read(base)
    if code != 0 or not diary.get("ok"):
        return {"status": "error", "why": diary.get("error") or t("Dreaming did not finish")}
    proposal = str(diary.get("proposal") or "")
    return {"status": "proposed" if proposal else "nothing", "proposal": proposal,
            "operations": len(diary.get("operations") or [])}


def _problems(steps: dict) -> bool:
    cli = steps.get("cli", {})
    if cli.get("result") == "problems" or any(
            item.get("status") in FAILED_STEP for item in (cli.get("items") or {}).values()):
        return True
    return any(steps.get(name, {}).get("status") in FAILED_STEP for name in ("orca", "dream"))


def run(*, check: bool = False, only: tuple[str, ...] = (), home: Path | None = None,
        state_dir: Path | None = None, vault: Path | None = None,
        runner=None, fetch_json=None, fetch_text=None, download=None, health=None) -> dict:
    """One pass, in the fixed order: a CLI on this machine may need the update before Orca starts."""
    wanted = {name.casefold() for name in only} or set(ORDER)
    home = resolve_home(home)
    state = resolve_state_dir(home, override=state_dir)
    vault = resolve_vault_data(home, override=vault)
    steps: dict[str, dict] = {}
    if "cli" in wanted:
        try:
            steps["cli"] = agent_cli_update.run(check=check)
        except Exception as exc:  # noqa: BLE001 - a step that raises is its own result, never the end of the pass
            steps["cli"] = {"result": "problems", "items": {}, "why": f"{type(exc).__name__}: {exc}"}
    if "orca" in wanted:
        try:
            steps["orca"] = orca_server_update.run(home=home, state_dir=state, check=check,
                                                   runner=runner, fetch_json=fetch_json,
                                                   fetch_text=fetch_text, download=download, health=health)
        except Exception as exc:  # noqa: BLE001 - the Orca step reports its own failure
            steps["orca"] = {"status": "error", "why": f"{type(exc).__name__}: {exc}"}
    if "dream" in wanted:
        try:
            steps["dream"] = _run_dream(check=check, home=home, state_dir=state, vault=vault)
        except Exception as exc:  # noqa: BLE001 - a Dreaming pass that raises is one failed duty
            steps["dream"] = {"status": "error", "why": f"{type(exc).__name__}: {exc}"}
    payload = {
        "at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "result": "problems" if _problems(steps) else "ok",
        "steps": steps,
    }
    if not check:
        record = read(home, state)
        record["last"] = payload
        try:
            write(record, home, state)
        except OSError as exc:  # nexgen: allow reason="the report still reaches the person when the record cannot be saved"
            payload["write_error"] = f"{type(exc).__name__}: {exc}"
    return payload
