"""The trial commands and `mcp check` for a person or a bot: preview, one JSON object, a time limit.

One job: turn the answer of `mcp_trials` and `mcp_check` into the shared machine shape. A preview runs the
same refusals as the real command and writes nothing.
"""
from __future__ import annotations

import time

from nexgen_core import mcp_check, mcp_trials
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def _answer(args, code: int, message: str, *, remedy: str, **fields) -> int:
    """Print one trial command's result in the form that was asked for."""
    if not getattr(args, "json", False):
        print(message)
        return code
    dry = bool(getattr(args, "dry_run", False))
    # In a preview `changed` means "would change", as it does for every command that edits the manifest.
    payload = {"name": args.name, "changed": code == 0, "dry_run": dry, "message": message, **fields}
    return machine_out.finish(code, payload, error=message, remedy=remedy)


def _trial_request(args) -> dict:
    return dict(
        targets_raw=args.targets, command=getattr(args, "server_command", None), args=list(args.args or []),
        url=getattr(args, "url", None), auth_env=getattr(args, "auth_env", None), env_pairs=list(args.env or []),
        readonly=getattr(args, "readonly", False), hours=args.hours,
    )


def cmd_try(args) -> int:
    run = mcp_trials.preview_try if args.dry_run else mcp_trials.cmd_try
    code, message = run(args.name, **_trial_request(args))
    return _answer(args, code, message, hours=args.hours,
                   remedy=t("Fix what the message says, then run the same command again."))


def _no_such_trial(args) -> str:
    return t("List the servers on trial with 'nexgen mcp trials'.")


def cmd_promote(args) -> int:
    code, message = mcp_trials.cmd_promote(args.name, dry_run=args.dry_run)
    return _answer(args, code, message, remedy=_no_such_trial(args))


def cmd_drop(args) -> int:
    if args.dry_run and args.name in mcp_trials.active():
        code, message = 0, t("{name}: the trial would end. Nothing was written.", name=args.name)
    elif args.dry_run:
        code, message = 1, t("{name} is not on trial here.", name=args.name)
    else:
        code, message = mcp_trials.cmd_drop(args.name)
    return _answer(args, code, message, remedy=_no_such_trial(args))


def _gateway_row(renderer, cli: str, timeout: float) -> dict:
    outcome = mcp_check.check_gateway(renderer, cli, timeout=timeout)
    return {"cli": cli, "ok": outcome.ok, "served": list(outcome.served), "problems": list(outcome.problems),
            "seconds": outcome.seconds}


def _direct_row(renderer, pair: tuple[str, str], timeout: float) -> dict:
    cli, name = pair
    outcome = mcp_check.check_direct(renderer, cli, name, timeout=min(timeout, 60.0))
    return {"cli": cli, "server": name, "ok": outcome.ok, "tools": outcome.tools, "tokens": outcome.tokens,
            "problem": outcome.problem, "seconds": outcome.seconds}


def _direct_targets(renderer, clis) -> list[tuple[str, str]]:
    """Each directly mounted server once, with the first CLI that mounts it."""
    found: dict[str, str] = {}
    for cli in clis:
        for name in sorted(renderer.load_resolved_servers(cli)):
            if name != mcp_check.GATEWAY:
                found.setdefault(name, cli)
    return [(cli, name) for name, cli in found.items()]


def _within_limit(items: list, check, timeout: float, limit: float) -> tuple[list[dict], list]:
    """Run `check` on each item until the whole time allowed is spent; returns (results, what was left out)."""
    deadline = time.monotonic() + limit
    results: list[dict] = []
    for index, item in enumerate(items):
        left = deadline - time.monotonic()
        if left <= 0:
            return results, items[index:]
        results.append(check(item, min(timeout, left)))
    return results, []


def check_json(args, clis: tuple[str, ...]) -> int:
    """`mcp check --json`: what each CLI is served, bounded by `--max-seconds` as a whole."""
    from nexgen_core.config import ConfigError
    from nexgen_core.renderer import McpRenderer

    renderer = McpRenderer()
    remedy = t("Run 'nexgen doctor' to see what is wrong, then run 'nexgen mcp check' again.")
    if not renderer.manifest_path.is_file():
        machine_out.emit(machine_out.failure(t("No MCP manifest at {path}", path=renderer.manifest_path), remedy))
        return 1
    direct = getattr(args, "direct", False)
    row = _direct_row if direct else _gateway_row
    try:
        items = _direct_targets(renderer, clis) if direct else list(clis)
        results, left_out = _within_limit(
            items, lambda item, timeout: row(renderer, item, timeout), args.timeout, args.max_seconds)
    except (ConfigError, OSError) as exc:
        machine_out.emit(machine_out.failure(str(exc), remedy))
        return 1
    failed = [r for r in results if not r["ok"]]
    error = ""
    if left_out:
        error = t("Stopped at the time limit of {seconds:g}s with checks left.", seconds=args.max_seconds)
    elif failed:
        error = t("{count} check(s) failed: see 'results'.", count=len(failed))
    payload = {"changed": False, "results": results}
    if left_out:
        payload["not_checked"] = [" ".join(i) if isinstance(i, tuple) else i for i in left_out]
    return machine_out.finish(1 if error else 0, payload, error=error, remedy=remedy)
