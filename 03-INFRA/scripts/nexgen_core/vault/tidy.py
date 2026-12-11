#!/usr/bin/env python3
"""`nexgen vault tidy`: one unattended pass over bot memory and the Vault.

One job: line up the steps of a nightly tidy pass -- check without a model,
collect what changed, ask one tool-less model for a JSON array of operations,
validate every operation, and save a proposal. `applica` currently falls back
to `proponi` until it can reuse an authenticated `vault-library` client.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from nexgen_core.cli import machine_out
from nexgen_core.errors import NexgenError
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home, resolve_state_dir, resolve_vault_data
from nexgen_core.processes import no_window_kwargs
from nexgen_core.vault.tidy_config import TidyConfig, TidyConfigError, config_path, load
from nexgen_core.vault.tidy_ops import Operation, TidyReplyError, parse_reply, plan
from nexgen_core.vault.tidy_prompt import build_prompt
from nexgen_core.vault.tidy_sources import Collected, TidyState, collect

STATE_NAME = "vault-tidy"
STATE_FILE = "state.json"
APPLY_FOLLOW_UP = (
    "Add a reusable authenticated vault-library client; each note write must use the computer token and record the bot or source computer as author."
)


class TidyModelError(NexgenError, RuntimeError):
    """The configured model could not be started, timed out, or failed."""


def load_state(path: Path) -> TidyState:
    """The previous snapshot, or an empty one when the file is missing or unreadable."""
    if not path.is_file():
        return TidyState()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return TidyState()
    if not isinstance(data, dict):
        return TidyState()
    rows = {str(key): [str(item) for item in value] for key, value in (data.get("rows") or {}).items()
            if isinstance(value, list)}
    return TidyState(
        last_run=str(data["last_run"]) if data.get("last_run") else None,
        notes={str(key): str(value) for key, value in (data.get("notes") or {}).items()},
        rows=rows,
        memory_files={str(key): str(value) for key, value in (data.get("memory_files") or {}).items()},
    )


def save_state(path: Path, state: TidyState) -> None:
    """Atomically store hashes only, never the collected memory text."""
    payload = {"last_run": state.last_run, "notes": state.notes,
               "rows": state.rows, "memory_files": state.memory_files}
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n")


def _next_state(previous: TidyState, collected: Collected, stamp: str) -> TidyState:
    """Remember reported inputs only, so inputs beyond this pass's limits remain pending."""
    current_note_paths = set(collected.note_snapshot)
    notes = {key: value for key, value in previous.notes.items() if key in current_note_paths}
    notes.update({item.rel: item.digest for item in collected.notes})
    current_memory = collected.row_snapshot
    rows = {}
    for key, hashes in current_memory.items():
        present = set(hashes)
        old = [value for value in previous.rows.get(key, []) if value in present]
        reported = [item.digest for item in collected.rows if item.key == key]
        rows[key] = list(dict.fromkeys(old + reported))
    current_memory_paths = set(collected.memory_snapshot)
    memory_files = {key: value for key, value in previous.memory_files.items() if key in current_memory_paths}
    reported_memory = {item.key: item.digest for item in collected.rows if item.kind == "note"}
    memory_files.update(reported_memory)
    return TidyState(last_run=stamp, notes=notes, rows=rows, memory_files=memory_files)


def ask_model(prompt: str, config: TidyConfig) -> str:
    """Run the configured command with the prompt on stdin and return its stdout."""
    if not config.model_command:
        raise TidyModelError(t("no model command is configured"))
    try:
        result = subprocess.run(
            list(config.model_command), input=prompt, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=config.model_timeout, check=False,
            **no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TidyModelError(str(exc)) from exc
    if result.returncode != 0:
        lines = (result.stderr or result.stdout or "").strip().splitlines()
        raise TidyModelError(f"exit {result.returncode}: {lines[-1] if lines else 'no output'}")
    return result.stdout


def _record(operation: Operation) -> dict:
    """One operation as a report or a machine reads it."""
    item = {"op": operation.kind, "refs": list(operation.refs), "status": operation.status,
            "reason": operation.reason, "paths": list(operation.paths)}
    if operation.commit:
        item["commit"] = operation.commit
    return item


def _write_report(base_state: Path, stamp: str, requested_mode: str, prompt: str, operations: list[Operation],
                  collected: Collected) -> Path:
    """Store a proposal summary, and the MCP client work still needed before writes can be enabled."""
    report = base_state / f"{stamp}-proposal.json"
    fallback = requested_mode == "applica"
    payload = {
        "mode": "proponi",
        "requested_mode": requested_mode,
        "created": stamp,
        "apply_fallback": fallback,
        "follow_up": APPLY_FOLLOW_UP if fallback else "",
        "collected": {"rows": len(collected.rows), "notes": len(collected.notes)},
        "prompt_chars": len(prompt),
        "operations": [_record(operation) for operation in operations],
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(report, json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n")
    return report


def _say(output: Callable[[str], object], message: str) -> None:
    output(message)


def check(*, vault: Path, home: Path, base_state: Path, config: TidyConfig,
          output: Callable[[str], object] = print, as_json: bool = False) -> int:
    """No model: 0 when there is something to tidy, 1 when there is not."""
    state = load_state(base_state / STATE_FILE)
    collected = collect(vault, home, config, state)
    changed = collected.has_work
    if as_json:
        machine_out.emit({"ok": True, "check": True, "changed": changed,
                          "rows": len(collected.rows), "notes": len(collected.notes)})
    elif changed:
        _say(output, t("Vault tidy: {rows} new bot-memory row(s), {notes} new or changed Vault note(s).",
                       rows=len(collected.rows), notes=len(collected.notes)))
    else:
        _say(output, t("Vault tidy: nothing new since the last pass."))
    return 0 if changed else 1


def _refuse(output: Callable[[str], object], message: str, as_json: bool, remedy: str = "") -> int:
    """One failure, said once in the shape the caller asked for."""
    if as_json:
        machine_out.emit(machine_out.failure(message, remedy))
    else:
        _say(output, message)
    return 1


def run(*, vault: Path, home: Path, base_state: Path, config: TidyConfig,
        ask: Callable[[str], str] | None = None, mode: str | None = None,
        today: str | None = None, output: Callable[[str], object] = print,
        as_json: bool = False, now: datetime | None = None) -> int:
    """One pass: collect, ask, validate, then report without writing notes or memory."""
    mode = mode or config.mode
    now = now or datetime.now(UTC)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    today = today or now.date().isoformat()
    state = load_state(base_state / STATE_FILE)
    collected = collect(vault, home, config, state, now=now)
    if not collected.has_work:
        if as_json:
            machine_out.emit({"ok": True, "mode": mode, "changed": False, "applied": 0,
                              "collected": {"rows": 0, "notes": 0}})
        else:
            _say(output, t("Vault tidy: nothing new since the last pass."))
        return 0
    prompt = build_prompt(collected, config)
    try:
        reply = ask(prompt) if ask is not None else ask_model(prompt, config)
    except TidyModelError as exc:
        return _refuse(output, t("Vault tidy: the model failed: {error}", error=exc), as_json,
                       t("Check model.command in {path}.", path=config_path(vault)))
    try:
        entries = parse_reply(reply)
    except TidyReplyError as exc:
        raw = base_state / f"{stamp}-reply.txt"
        raw.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(raw, reply or "", newline="\n")
        return _refuse(output, t("Vault tidy: the reply could not be used ({error}). Saved to {path}.", error=exc, path=raw),
                       as_json, t("Check that model.command prints one JSON array and no prose."))
    operations = plan(entries, collected, vault, config, today)
    fallback = mode == "applica"
    report = _write_report(base_state, stamp, mode, prompt, operations, collected)
    save_state(base_state / STATE_FILE, _next_state(state, collected, stamp))
    payload = {
        "ok": True, "mode": "proponi", "requested_mode": mode,
        "apply_fallback": fallback, "changed": False, "report": str(report),
        "follow_up": APPLY_FOLLOW_UP if fallback else "",
        "collected": {"rows": len(collected.rows), "notes": len(collected.notes)},
        "operations": [_record(operation) for operation in operations],
    }
    if as_json:
        machine_out.emit(payload)
    elif fallback:
        _say(output, t("Vault tidy: apply is not available yet. Proposal saved to {path}; no Vault or bot memory was changed. Follow-up: {follow_up}",
                       path=report, follow_up=APPLY_FOLLOW_UP))
    else:
        _say(output, t("Vault tidy: proposal saved to {path}. Nothing was changed.", path=report))
    return 0


def main(argv: list[str] | None = None) -> int:
    """`--check` (no model), `--dry-run` (propose), `--json`, `--config`."""
    parser = argparse.ArgumentParser(prog="nexgen vault tidy", add_help=True)
    parser.add_argument("--check", action="store_true",
                        help=t("Report whether there is anything to tidy, without a model"))
    parser.add_argument("--dry-run", action="store_true", help=t("Propose only, change nothing"))
    parser.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    parser.add_argument("--config", metavar="PATH", help=t("Read this config file instead of the Vault's"))
    args = parser.parse_args(argv)
    vault = resolve_vault_data()
    home = resolve_home()
    base_state = resolve_state_dir() / STATE_NAME
    try:
        config = load(vault, args.config)
    except TidyConfigError as exc:
        return _refuse(print, t("Vault tidy: {error}", error=exc), args.json)
    if args.check:
        return check(vault=vault, home=home, base_state=base_state, config=config, as_json=args.json)
    mode = "proponi" if args.dry_run else config.mode
    return run(vault=vault, home=home, base_state=base_state, config=config, mode=mode, as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
