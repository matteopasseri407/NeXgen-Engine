"""The verbs that act on the engine: align, diagnose, update.

Every function here receives already-parsed arguments and returns an exit
code. None of them decide how to format output: formatting is a decision
made exactly once, at the edge, in `__init__.py`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from nexgen_core.cli.remotes_file import RemotesFileError, read_remotes_file
from nexgen_core.files import atomic_write_text
from nexgen_core.action_notes import is_error, is_warning  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t
from nexgen_core.marks import safe_mark as _safe_mark
from nexgen_core.marks import safe_text
from nexgen_core.paths import (
    remotes_config,
    resolve_vault_data,
)


def _all(args) -> list[str]:
    """The arguments the dispatcher didn't recognize, in their original order."""
    return list(getattr(args, "passthrough", []) or [])


def _register_sync(sub) -> None:
    """Verbi di allineamento: installano, pianificano e applicano."""
    # Listed here for --help only: `nexgen release ...` is handed to the release
    # rules' own parser before this dispatcher parses anything. It is a maintainer
    # tool, so an installation that is not registered does not see it in the listing;
    # the verb still exists there, and the refusal names the reason.
    from nexgen_core import maintainer

    release_help = {"help": t("Maintainers: ship a release in one command ('nexgen release ship --help')")}
    sub.add_parser("release", **(release_help if maintainer.tools_available() else {}))
    p = sub.add_parser("sync", aliases=["apply"], help=t("Align this machine now"))
    p.add_argument("--offline", "--allow-offline", dest="allow_offline", action="store_true",
                   help=t("Proceed even without reaching the remote"))
    p.add_argument("--skip-mcp", action="store_true",
                   help=t("Don't regenerate the connector configurations"))
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help=t("Print the plan instead of applying it (never writes, never fetches)"))
    p.add_argument("--check", action="store_true",
                   help=t("Like --dry-run, but exits non-zero when drift is found (for CI)"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format: one object saying what changed"))
    # `nexgen sync apply` is how the first-run installer and older launchers have always called it.
    p.add_argument("legacy_word", nargs="?", choices=["apply"], help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_sync, mode="apply")

    p = sub.add_parser("plan", help=t("Show what an apply would change, without changing anything"))
    p.add_argument("--check", action="store_true",
                   help=t("Exit non-zero when drift is found"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format, with provenance"))
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("init", help=t("First-run installer: prepares the vault and aligns this machine"))
    p.add_argument("--yes", action="store_true", help=t("Ask nothing: use the default answer to every question"))
    p.add_argument("--json", action="store_true",
                   help=t("Print what was done and what is left as one JSON object (asks nothing)"))
    p.add_argument("--advanced", action="store_true",
                   help=t("Ask the detailed questions: how many assistants, machines, where the services live"))
    p.add_argument("--local", action="store_true",
                   help=t("Single machine: no questions, no secrets, no remote required"))
    p.add_argument("--check", "--dry-run", dest="check", action="store_true",
                   help=t("Checks only: no questions and no writes"))
    p.add_argument("--root", default=None, help=t("Vault root (default: the repository folder)"))
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("runtime", help=t("The engine's own Python environment (libraries the lane needs)"))
    runtime_sub = p.add_subparsers(dest="runtime_action", required=True)
    runtime_sub.add_parser("check", help=t("Exit non-zero when an essential library cannot be imported"))
    runtime_sub.add_parser("ensure", help=t("Create or repair the environment from the engine's dependency list"))
    p.set_defaults(func=cmd_runtime)

    p = sub.add_parser("import", help=t("Generate manifest stubs from a live CLI config (read-only, on stdout)"))
    p.add_argument("--from", dest="source", required=True,
                   choices=["claude", "claudecode", "claude-desktop", "codex", "antigravity", "opencode"],
                   help=t("The CLI whose live config to read"))
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help=t("Print to stdout only (the default; accepted for explicitness)"))
    p.add_argument("--apply", action="store_true",
                   help=t("Write the stubs into the manifest (backup + validation + rollback)"))
    p.set_defaults(func=cmd_import)
    p = sub.add_parser("guard", help=t("The recurring alignment cycle (never publishes)"))
    p.add_argument("--offline", "--allow-offline", dest="allow_offline", action="store_true")
    p.add_argument("--skip-mcp", action="store_true")
    p.set_defaults(func=cmd_sync, mode="guard")

    p = sub.add_parser("pull", help=t("Download the data without regenerating derived files"))
    p.add_argument("--offline", "--allow-offline", dest="allow_offline", action="store_true")
    p.set_defaults(func=cmd_sync, mode="pull", skip_mcp=False)

    p = sub.add_parser("preflight", help=t("Check the configuration without writing anything"))
    p.set_defaults(func=cmd_sync, mode="preflight", allow_offline=False, skip_mcp=False)


def _register_doctor(sub) -> None:
    """Verbo di diagnosi."""
    p = sub.add_parser("doctor", help=t("Tell me if something's wrong"))
    p.add_argument("-v", "--verbose", action="store_true", help=t("List everything that was checked"))
    p.add_argument("--strict", action="store_true", help=t("Also treat undetermined results as failures"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    p.add_argument("--summary", action="store_true", help=t("A one-line summary"))
    p.add_argument("--fix", "--remedy", dest="fix", action="store_true",
                   help=t("Apply the available automatic remedies"))
    p.add_argument("--timings", action="store_true",
                   help=t("Print how long each check took, slowest first"))
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help=t("With --fix: list the manifest lines it would change and write nothing"))
    p.set_defaults(func=cmd_doctor)


def _register_info(sub) -> None:
    """Stato e verbi interni invocati dai timer, non dalle persone."""
    p = sub.add_parser("info", aliases=["status"], help=t("Visual system status and architecture dashboard"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    p.add_argument("--all", action="store_true", help=t("List every skill, not only the third-party and the changed ones"))
    p.set_defaults(func=cmd_info)

    # The options are the updater's own: `-h` is left to it, so `nexgen update --help` lists them in one language.
    p = sub.add_parser("update", help=t("Update the engine, with confirmation"), add_help=False)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("upgrades", help=t("Show me what's moved upstream"))
    p.set_defaults(func=cmd_upgrades)

    p = sub.add_parser("inventory", help=t("What's installed on this machine, without touching anything"))
    p.set_defaults(func=cmd_inventory)

    p = sub.add_parser("config", help=t("Show the resolved remote configuration"))
    p.add_argument("field", choices=["authoritative_remote", "mirrors"])
    p.add_argument("value", nargs="?", default=None, help=t("New value; writes remotes.yaml"))
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("notify", help=t("Show me what an alert looks like on this screen"))
    p.add_argument("--test", action="store_true", help=t("Send one sample notification now"))
    p.set_defaults(func=cmd_notify)

    # Internal verbs: invoked by timers, not by people.
    p = sub.add_parser("heartbeat", help=t("Liveness beat and maintenance tasks (internal use)"))
    p.set_defaults(func=cmd_heartbeat)

    p = sub.add_parser("notify-failure", help=t("Alert for a guard unit that failed to start (internal use)"))
    p.add_argument("unit", nargs="?", default=t("a guard unit"))
    p.set_defaults(func=cmd_notify_failure)

    p = sub.add_parser("bootstrap-alerts", help=t("Diagnose and alert only on failures (internal use)"))
    p.set_defaults(func=cmd_bootstrap_alerts)


def register(sub) -> None:
    """Declares the engine's verbs on the dispatcher."""
    _register_sync(sub)
    _register_doctor(sub)
    _register_info(sub)


def _action_mark(act: str) -> tuple[str, str]:
    """The mark and the text for one action line, from its own prefix."""
    if is_error(act):
        return _safe_mark("✗"), act.split("] ", 1)[-1]
    if is_warning(act):
        return _safe_mark("!"), act.split("] ", 1)[-1]
    return _safe_mark("✓"), act


def _unusable_machine(args) -> int | None:
    """Exit code 1, after saying why, when the Vault is not there or a manifest does not load; None when sound.

    Both are answered before the plan or the alignment reaches Git: a missing Vault otherwise surfaces as
    a branch complaint, and a broken manifest as a plan that reports no drift.
    """
    from nexgen_core.cli import machine_out
    from nexgen_core.config import ConfigError, load_mcp_manifest, load_skills_manifest
    from nexgen_core.paths import mcp_manifest, skills_manifest

    vault = resolve_vault_data()
    error = remedy = ""
    if not vault.is_dir():
        error = t("The Vault folder {path} does not exist.", path=vault)
        remedy = t("Run 'nexgen init' to set this machine up, or point KNOWLEDGE_VAULT_PATH at the right folder.")
    else:
        for path, load in ((mcp_manifest(vault), load_mcp_manifest), (skills_manifest(vault), load_skills_manifest)):
            if not path.is_file():
                continue
            try:
                load(path)
            except ConfigError as exc:
                error, remedy = str(exc), t("Fix the manifest named above (its backup sits beside it), then run the command again.")
                break
    if not error:
        return None
    if getattr(args, "json", False):
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error, file=sys.stderr)
        print(remedy, file=sys.stderr)
    return 1


def cmd_sync(args) -> int:
    from nexgen_core.deposit_env import load_deposit_into_environment

    load_deposit_into_environment()
    if getattr(args, "dry_run", False) or getattr(args, "check", False):
        return cmd_plan(args)
    refused = _unusable_machine(args)
    if refused is not None:
        return refused
    from nexgen_core.guard import GuardMode, GuardRunner

    runner = GuardRunner()
    run = lambda: runner.run(  # noqa: E731 - one call, named so both outputs share it
        mode=GuardMode(args.mode),
        allow_offline=getattr(args, "allow_offline", False),
        skip_mcp=getattr(args, "skip_mcp", False),
    )
    if getattr(args, "json", False):
        return _sync_json(run)
    res = run()
    for act in res.actions_taken:
        mark, text = _action_mark(act)
        print(f"  {mark} {text}")
    print(res.message)
    return res.exit_code


def _sync_json(run) -> int:
    """`sync --json`: what the alignment did as one object; failure carries the reason and the next command."""
    from nexgen_core.cli import machine_out

    holder: dict = {}

    def go() -> int:
        holder["res"] = run()
        return holder["res"].exit_code

    code, _out, err = machine_out.run_quietly(go)
    res = holder["res"]
    actions = [_action_mark(act)[1] for act in res.actions_taken]
    # A warning or an error is something the cycle reported, not something it changed.
    changed = any(not (is_error(act) or is_warning(act)) for act in res.actions_taken)
    payload = {"changed": changed, "actions": actions, "message": res.message}
    return machine_out.finish(
        code, payload, error=res.message or machine_out.first_line(err),
        remedy=t("Run 'nexgen doctor' to see what is wrong, fix it, then run 'nexgen sync' again."),
    )


def cmd_plan(args) -> int:
    """The single plan object, in its human or machine view."""
    from nexgen_core.plan import build_sync_plan

    refused = _unusable_machine(args)
    if refused is not None:
        return refused
    plan = build_sync_plan()
    if getattr(args, "json", False):
        print(json.dumps(plan.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(t("Plan for {vault} (engine {version}, branch {branch}, commit {commit})",
                vault=plan.vault, version=plan.engine_version,
                branch=plan.branch or "?", commit=plan.commit or "?"))
        for note in plan.git_notes:
            print(f"  git: {note}")
        if plan.drift:
            print(t("DRIFT: an apply would change or unblock the following:"))
            for action in plan.planned_actions:
                print(f"  -> {action}")
        else:
            print(t("No drift in the probed domains (see 'not checked here' below for the rest)."))
        for line in plan.in_sync:
            print(t("  aligned: {line}", line=line))
        for line in plan.needs_attention:
            print(t("  needs attention: {line}", line=line))
        for line in plan.not_checked:
            print(t("  not checked here: {line}", line=line))
    if getattr(args, "check", False) and plan.drift:
        return 1
    return 0


def cmd_init(args) -> int:
    from nexgen_core import bootstrap

    argv: list[str] = []
    if getattr(args, "check", False):
        # `init --check` used to drop the flag and run the real installation.
        argv.append("--check")
    for flag in ("local", "yes", "json", "advanced"):
        if getattr(args, flag, False):
            argv.append(f"--{flag}")
    if getattr(args, "root", None):
        argv.extend(["--root", args.root])
    return bootstrap.main(argv)


def cmd_runtime(args) -> int:
    from nexgen_core import runtime
    from nexgen_core.paths import installed_as_package, resolve_engine_root, resolve_runtime_dir

    def check() -> int:
        missing = runtime.missing_imports()
        if missing:
            print(t("Missing: {names}", names=", ".join(runtime.ESSENTIAL_IMPORTS[m] for m in missing)))
            return 1
        print(t("Every essential library can be imported."))
        return 0

    if args.runtime_action == "check":
        return check()
    if installed_as_package():
        print(t("This engine is installed as a package: its own environment is the runtime."))
        return check()
    try:
        result = runtime.ensure_runtime(resolve_runtime_dir(), resolve_engine_root().parent)
    except runtime.RuntimeProvisionError as exc:
        print(f"nexgen runtime: {exc}", file=sys.stderr)
        return 1
    print(t("Engine environment: {detail}.", detail=result.detail))
    return 0


def cmd_import(args) -> int:
    from nexgen_core import renderer_cli

    if getattr(args, "apply", False) and getattr(args, "dry_run", False):
        # Mutually exclusive by hand: the error must name the two flags and
        # why, and this is where the combination is decided.
        print(t("STOP: --dry-run and --apply contradict each other; pick one."), file=sys.stderr)
        return 2
    target = "claude" if args.source == "claudecode" else args.source
    argv = ["--adopt", target]
    if getattr(args, "apply", False):
        argv.append("--apply")
    return renderer_cli.main(argv)


def cmd_doctor(args) -> int:
    from nexgen_core.doctor import Doctor, diagnose, render_report

    if getattr(args, "dry_run", False):
        return _doctor_dry_run(Doctor().manifest_repairs(dry_run=True), as_json=args.json)
    report = diagnose(summary=args.summary, fix=args.fix)
    return render_report(
        report,
        as_json=args.json,
        summary=args.summary,
        verbose=args.verbose,
        timings=getattr(args, "timings", False),
        strict=args.strict,
    )


def _doctor_dry_run(repairs: list[dict], *, as_json: bool) -> int:
    """`nexgen doctor --dry-run`: the manifest lines `--fix` would change, listed and not written."""
    from nexgen_core.doctor import describe_repair

    if as_json:
        print(json.dumps({"dry_run": True, "repairs": repairs}, ensure_ascii=False, indent=2))
        return 0
    if not repairs:
        print(t("Nothing in the manifests needs repair."))
        return 0
    for item in repairs:
        print(describe_repair(item))
    print(t("Nothing was written. Run 'nexgen doctor --fix' to make these changes."))
    return 0


def cmd_update(args) -> int:
    from nexgen_core.updater import main as updater_main

    return updater_main(_all(args))


def cmd_upgrades(args) -> int:
    from nexgen_core.updater import EngineUpdater

    return EngineUpdater.main(["--check"])


def cmd_config(args) -> int:
    from nexgen_core.git_ops import resolve_remotes

    vault_data = resolve_vault_data()
    if getattr(args, "value", None) is not None:
        if args.field != "authoritative_remote":
            print(t(
                "Only 'authoritative_remote' can be set from the command line; "
                "mirrors are edited in remotes.yaml.",
            ), file=sys.stderr)
            return 2
        return _set_authoritative_remote(vault_data, args.value)

    auth_remote, mirrors = resolve_remotes(vault_data)
    print(auth_remote if args.field == "authoritative_remote" else "\n".join(mirrors))
    return 0


def _set_authoritative_remote(vault_data: Path, remote: str) -> int:
    """Names the authoritative remote in sync/remotes.yaml, keeping the rest.

    The command exists because the installer's own message says so: a
    single-machine install that named the wrong remote has no other way to
    fix it. The file is the vault's content, so the write is left uncommitted
    on purpose: publishing is a decision made by a separate command.
    """
    path = remotes_config(vault_data)
    try:
        data = read_remotes_file(path)
    except RemotesFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    data["schema_version"] = data.get("schema_version", 1)
    data["authoritative_remote"] = remote.strip()
    data.setdefault("mirrors", [])
    body = (
        "# Written by the installer. `nexgen config authoritative_remote <name>`\n"
        "# changes it; see docs/sync-contract.md for what the two fields mean.\n"
        + yaml.safe_dump(data, sort_keys=False)
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, body)
    except OSError as exc:
        print(t("Could not write {path}: {error}", path=path, error=exc), file=sys.stderr)
        return 1
    print(t("Authoritative remote set to '{remote}'.", remote=remote.strip()))
    print(t(
        "I saved the new setting but did not publish it. Run: nexgen vault push {file}",
        file="03-INFRA/agent-universal-layer/sync/remotes.yaml",
    ))
    return 0


def cmd_heartbeat(args) -> int:
    from nexgen_core.beat import Heartbeat
    from nexgen_core.deposit_env import load_deposit_into_environment

    load_deposit_into_environment()
    res = Heartbeat().run_beat()
    status = t("active") if res["liveness_ok"] else t("stalled")
    print(t("Heartbeat: {status} ({message})", status=status, message=res["liveness_msg"]))
    return 0 if res["liveness_ok"] else 1


def cmd_notify(args) -> int:
    """Sends one sample notification, so a person can see whether it arrives.

    The desktop channel only, with no debounce: the question this verb answers is
    "does this computer show my alerts", which the alerting path itself cannot
    answer, because it is allowed to stay quiet and because a delivered alert is
    never repeated.
    """
    from nexgen_core import notify
    from nexgen_core.alerts import TEST_NOTIFICATION

    title, message, action = TEST_NOTIFICATION.say()
    if not getattr(args, "test", False):
        print(f"{title}\n{message}\n{action}")
        print(t("Add --test to show this on the screen now."))
        return 0
    if not notify.desktop_is_available():
        print(t("This computer has no desktop that can show a notification."), file=sys.stderr)
        return 1
    if notify.send_desktop(title, f"{message}\n\n{action}"):
        print(t("Sent: the notification should be on your screen now."))
        return 0
    print(
        t("The notification could not be shown. Try again from inside the desktop session, then run: nexgen doctor"),
        file=sys.stderr,
    )
    return 1


def cmd_notify_failure(args) -> int:
    from nexgen_core.alerts import UNIT_NOT_STARTED
    from nexgen_core.megaphone import Megaphone

    unit = args.unit
    title, message, action = UNIT_NOT_STARTED.say()
    # The unit name stays in the console line, where whoever debugs reads it. What
    # reaches the screen says what stopped working, not what a `.service` is.
    if not Megaphone().send_alert(
        title=title,
        message=message,
        action=action,
        alert_key=f"notify-failure-{unit}",
    ):
        print(
            t("notify-failure: {summary} (no alert channel configured)", summary=f"{unit}: {message}"),
            file=sys.stderr,
        )
    return 0


def cmd_bootstrap_alerts(args) -> int:
    from nexgen_core.alerts import MACHINE_PROBLEMS
    from nexgen_core.doctor import Doctor
    from nexgen_core.megaphone import Megaphone

    report = Doctor().run_diagnostics(apply_remedies=False)
    if report.has_failures:
        title, message, action = MACHINE_PROBLEMS.say()
        Megaphone().send_alert(
            title=title,
            message=message,
            action=action,
            alert_key="bootstrap-alerts-doctor",
        )
    print(t("Diagnostics complete (failures={failures}, ok={ok}).", failures=len(report.broken), ok=report.ok_count))
    return report.exit_code()


def cmd_inventory(args) -> int:
    """What's actually on this machine, compared against what should be there."""
    from nexgen_core.tools.info import inventory_lines

    lines, code = inventory_lines()
    for line in lines:
        print(safe_text(line))
    return code


def cmd_info(args) -> int:
    """Renders the visual system dashboard."""
    from nexgen_core.tools.info import render_info
    as_json = getattr(args, "json", False)
    print(safe_text(render_info(as_json=as_json, show_all=getattr(args, "all", False))))
    return 0
