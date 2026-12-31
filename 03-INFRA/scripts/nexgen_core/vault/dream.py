#!/usr/bin/env python3
"""Dreaming's command: collect, review, report and optionally promote a saved plan."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from nexgen_core import secret_shapes
from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.lock import HostLock, LockTimeoutError
from nexgen_core.paths import resolve_home, resolve_state_dir, resolve_vault_data
from nexgen_core.processes import no_window_kwargs
from nexgen_core.vault import (
    dream_apply, dream_decided, dream_diary, dream_light, dream_read, dream_usage, promote, proposals,
)
from nexgen_core.vault.dream_config import DreamConfig, load
from nexgen_core.vault.dream_ops import DreamReplyError, Operation, parse_reply, plan
from nexgen_core.vault.dream_prompt import build_prompt
from nexgen_core.vault.dream_sources import Collected, collect
from nexgen_core.vault.dream_state import STATE_FILE, load_state, next_state, save_state
from nexgen_core.vault.git_utils import git


STATE_NAME = "dreaming"
ERROR_TAIL_CHARS = 300
CHECK_WORK, CHECK_IDLE, CHECK_ERROR = 0, 1, 2
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_USAGE_LIMIT_RE = re.compile(
    r"(?i)(usage limit|rate limit|hit (?:your|the) (?:usage )?limit|limit (?:has been )?reached"
    r"|quota (?:exceeded|exhausted|reached)|too many requests|out of quota"
    r"|insufficient credits|credit balance)")


class DreamModelError(NexgenError, RuntimeError):
    """The configured model failed before returning a usable answer."""


def _failure_text(result: subprocess.CompletedProcess[str]) -> str:
    """Exit code, a plain usage-limit note, and a short redacted tail of the error text."""
    raw = _ANSI_RE.sub("", result.stderr or result.stdout or "")
    text = " ".join(raw.split())
    for name, value in os.environ.items():
        if len(value) >= 6 and secret_shapes.is_secret_name(name):
            text = text.replace(value, secret_shapes.REDACTED)
    text = secret_shapes.redact(text)
    parts = [f"exit {result.returncode}"]
    if _USAGE_LIMIT_RE.search(text):
        parts.append(t("the usage limit was reached"))
    if text:
        tail = text if len(text) <= ERROR_TAIL_CHARS else "…" + text[-(ERROR_TAIL_CHARS - 1):]
        parts.append(tail)
    return ": ".join(parts)


def ask_model(prompt: str, config: DreamConfig) -> str:
    """Run the configured executable with only the collected excerpts on stdin."""
    try:
        result = subprocess.run(
            list(config.model_command), input=prompt, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=config.model_timeout, check=False,
            **no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DreamModelError(type(exc).__name__) from exc
    if result.returncode:
        raise DreamModelError(_failure_text(result))
    return result.stdout


def check(*, vault: Path, home: Path, base_state: Path, config: DreamConfig,
          output: Callable[[str], object] = print, as_json: bool = False) -> int:
    """Exit 0 with something to review and 1 with nothing (or Dreaming off); a failure raises, `command` exits 2."""
    from nexgen_core.cli.machine_out import emit

    if not vault.is_dir():
        raise NexgenError(t("The Vault folder does not exist: {path}.", path=vault))
    collected = (collect(vault, home, config, load_state(base_state / STATE_FILE), include_related=False)
                 if config.model_command else Collected())
    if as_json:
        emit({"ok": True, "changed": collected.has_work, "enabled": bool(config.model_command),
              "rows": len(collected.rows), "notes": len(collected.notes)})
    elif collected.has_work:
        output(t("Dreaming: {rows} bot-memory items and {notes} Vault notes to review.",
                 rows=len(collected.rows), notes=len(collected.notes)))
    elif config.model_command:
        output(t("Dreaming: nothing to review."))
    return CHECK_WORK if collected.has_work else CHECK_IDLE


def _review(vault: Path, collected: Collected, config: DreamConfig, date: str,
            ask: Callable[[str], str]) -> tuple[list[Operation], str, dict | None]:
    """Plan deterministic changes first, and send only open decisions to the model."""
    light = dream_light.entries(collected)
    operations = plan(light, collected, vault, config, date)
    remaining = dream_light.remaining(collected, operations)
    if not remaining.has_work:
        return operations, "", None
    usage = dream_usage.spent()
    try:
        reply, usage = dream_usage.read(ask(build_prompt(remaining, config)))
        entries = parse_reply(reply)
    except (DreamModelError, DreamReplyError) as exc:
        return operations, t("The model could not finish the review ({error}).", error=exc), usage
    return plan(entries, remaining, vault, config, date, previous=operations), "", usage


def _save_plan(vault: Path, state: Path, stamp: str, base: str, branch: str,
               operations: list[Operation]) -> str:
    """Reuse the groom proposal envelope with a machine-readable tranche."""
    tranche = json.dumps({"branch": branch, "operations": [asdict(op) for op in operations]},
                         ensure_ascii=False, sort_keys=True)
    return proposals.save(state, vault=vault, head=base, tranche=tranche,
                          log=state / "diary" / "latest", timestamp=stamp)


def _apply_saved(vault: Path, state: Path, stamp: str, proposal_id: str,
                 *, require_original_head: bool = False) -> tuple[dict, list[Operation], int]:
    """A later yes can apply unchanged notes even if unrelated notes have since changed."""
    def refuse(message):
        return proposals.ProposalError(message)

    proposal = proposals.load_for_vault(state, vault, proposal_id, refuse)
    tranche = json.loads(proposal.tranche)
    # Older proposals recorded an Orca removal outcome which is no longer used.
    operations = [Operation(**{key: value for key, value in item.items() if key != "memory"})
                  for item in tranche["operations"]]
    base = proposals.clean_head(vault)
    branch = git(vault, "rev-parse", "--abbrev-ref", "HEAD").strip() if base else ""
    if not base:
        raise proposals.ProposalError(t("Commit or stash the Vault's changes before applying Dreaming."))
    if branch != tranche["branch"] or branch == "HEAD" or (require_original_head and base != proposal.head):
        raise proposals.ProposalError(t("The Vault changed during Dreaming."))
    ledger = state / "proposals" / f"{proposal_id}.json"
    record, code = dream_apply.apply(vault, state, ledger, f"{stamp}-{proposal_id[-12:]}", base, branch, operations)
    if not record.get("promoted"):
        for op in operations:
            if op.status == "valid":
                op.status, op.reason = "failed", t("The promotion was blocked.")
    return record, operations, code


def _result(vault: Path, state: Path, stamp: str, proposal_id: str,
            *, automatic: bool = False) -> tuple[dict, list[Operation], int]:
    """Turn promotion results into a diary entry even when approval was refused."""
    try:
        record, operations, code = _apply_saved(vault, state, stamp, proposal_id, require_original_head=automatic)
    except (NexgenError, OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"error": str(exc)}, [], 1
    error = record.get("error") or record.get("blocked_reason")
    if record.get("publish_error"):
        error = t("Dreaming could not publish the Vault changes.")
    return {"error": error, "changed": bool(record.get("promoted")), "pushed": bool(record.get("pushed")),
            "quarantine": record.get("clone") if not record.get("promoted") else None}, operations, code


def _pass(vault: Path, home: Path, base_state: Path, config: DreamConfig, mode: str, now: datetime,
          date: str, ask: Callable[[str], str]) -> tuple[dict, list[Operation], int]:
    """Prepare a fresh proposal and apply it only when the configured mode requests it."""
    previous = load_state(base_state / STATE_FILE)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    base = promote.clone_head(vault)
    branch = git(vault, "rev-parse", "--abbrev-ref", "HEAD").strip()
    collected = collect(vault, home, config, previous, now=now)
    operations, model_error, usage = _review(vault, collected, config, date, ask)
    dream_decided.hold_back(operations, base_state)
    usage = dream_usage.total([usage, *dream_read.confirm(operations, collected, ask)])
    payload = {"mode": mode, "changed": False, "proposal": None,
               "collected": {"rows": len(collected.rows), "notes": len(collected.notes)}}
    if usage:
        payload["model"] = usage
    code = int(bool(model_error))
    if any(op.status != "skipped" for op in operations):
        proposal_id = _save_plan(vault, base_state, stamp, base, branch, operations)
        payload["proposal"] = proposal_id
        if mode == "applica":
            result, applied, apply_code = _result(vault, base_state, stamp, proposal_id, automatic=True)
            payload.update(result)
            if not applied and apply_code:
                for op in operations:
                    if op.status == "valid":
                        op.status, op.reason = "failed", t("The promotion was blocked.")
            else:
                operations = applied
            code = code or apply_code
    if model_error:
        payload["error"] = " ".join(filter(None, (payload.get("error"), model_error)))
    if not model_error and collected.has_work:
        save_state(base_state / STATE_FILE, next_state(previous, collected, stamp))
    return payload, operations, code


def run(*, vault: Path, home: Path, base_state: Path, config: DreamConfig,
        ask: Callable[[str], str] | None = None, mode: str | None = None,
        today: str | None = None, output: Callable[[str], object] = print,
        as_json: bool = False, now: datetime | None = None, proposal: str | None = None) -> int:
    """Serialize passes and later approvals on this computer, and save each result."""
    now = now or datetime.now(UTC)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    if not (ask or config.model_command or proposal):
        if as_json:
            dream_diary.show({"ok": True, "enabled": False}, output, as_json=True)
        return 0
    try:
        if base_state.resolve().is_relative_to(vault.resolve()):
            raise proposals.ProposalError(t("Dreaming state must be outside the Vault."))
        with HostLock(lock_path=base_state / "dream.lock", timeout=1, command_name="vault dream"):
            if proposal:
                payload, operations, code = _result(vault, base_state, stamp, proposal)
                payload.update(mode="applica", proposal=proposal)
            else:
                payload, operations, code = _pass(vault, home, base_state, config, mode or config.mode, now,
                                                  today or now.date().isoformat(),
                                                  ask or (lambda prompt: ask_model(prompt, config)))
            payload = dream_diary.write(base_state, stamp, {**payload, "ok": code == 0}, operations)
    except (NexgenError, LockTimeoutError, OSError, ValueError) as exc:
        payload, code = {"ok": False, "error": str(exc)}, 1
    dream_diary.show(payload, output, as_json=as_json)
    return code


def arguments(parser: argparse.ArgumentParser) -> None:
    """Register the same Dreaming arguments at both CLI entry points."""
    parser.add_argument("action", nargs="?", choices=("apply",))
    exclusive = parser.add_mutually_exclusive_group()
    exclusive.add_argument("--check", action="store_true", help=t("Check whether Dreaming has work without a model"))
    exclusive.add_argument("--dry-run", action="store_true", help=t("Propose only, change nothing"))
    exclusive.add_argument("--last", action="store_true", help=t("Show the last Dreaming diary entry"))
    parser.add_argument("--proposal", metavar="ID", help=t("Apply the saved Dreaming proposal with this ID"))
    parser.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    parser.add_argument("--config", metavar="PATH", help=t("Read this config file instead of the Vault's"))


def command(args) -> int:
    """Dispatch a model-free status, a stored approval, or a fresh pass."""
    if getattr(args, "passthrough", None):
        dream_diary.show({"ok": False, "error": t("Unknown Dreaming arguments. See 'nexgen vault dream --help'.")},
                         as_json=args.json)
        return 2
    if bool(args.proposal) != bool(args.action) or (args.action and (args.check or args.last or args.dry_run)):
        dream_diary.show({"ok": False, "error": t("Use 'nexgen vault dream apply --proposal ID' to approve a proposal.")},
                         as_json=args.json)
        return 2
    failed = CHECK_ERROR if args.check else 1
    state = None
    try:
        vault, state = resolve_vault_data(), resolve_state_dir() / STATE_NAME
        if args.last:
            diary = dream_diary.read(state)
            dream_diary.show(diary, as_json=args.json)
            return int(not diary.get("ok"))
        config = load(vault, args.config)
        if args.check:
            return check(vault=vault, home=resolve_home(), base_state=state, config=config, as_json=args.json)
        return run(vault=vault, home=resolve_home(), base_state=state, config=config,
                   mode="proponi" if args.dry_run else None, proposal=args.proposal, as_json=args.json)
    except Exception as exc:  # noqa: BLE001 - an uncaught one would exit 1, which a check reads as "nothing to do"
        expected = isinstance(exc, (NexgenError, OSError, ValueError))
        if not (expected or args.check):
            raise
        payload = {"ok": False, "error": str(exc) if expected else f"{type(exc).__name__}: {exc}"}
        if args.check and state:
            _note_broken_check(state, payload)
        dream_diary.show(payload, as_json=args.json)
        return failed


def _note_broken_check(state: Path, payload: dict) -> None:
    """Leave a broken check in the diary, so that `--last` tells it the next morning."""
    try:
        dream_diary.write(state, datetime.now(UTC).strftime("%Y%m%d-%H%M%S"), payload, [])
    except OSError as exc:  # nexgen: allow reason="the failure is still printed and the exit code is still 2"
        payload["error"] += f" ({exc})"


def main(argv: list[str] | None = None) -> int:
    """Run Dreaming directly with the same arguments as the installed command."""
    parser = argparse.ArgumentParser(prog="nexgen vault dream")
    arguments(parser)
    return command(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
