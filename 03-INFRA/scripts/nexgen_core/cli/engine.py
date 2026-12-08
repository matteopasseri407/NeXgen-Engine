"""The verbs that act on the engine: align, diagnose, update.

Every function here receives already-parsed arguments and returns an exit
code. None of them decide how to format output: formatting is a decision
made exactly once, at the edge, in `__init__.py`.
"""
from __future__ import annotations

import argparse
import json
import sys

from nexgen_core.cli.runtime_cmds import cmd_runtime
from nexgen_core.cli.machine_out import add_write_options
from nexgen_core.cli.sync_registration import register_plan_and_init, register_runtime
from nexgen_core.action_notes import is_error, is_warning  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli.config_cmds import cmd_config
from nexgen_core.cli.import_cmds import cmd_import
from nexgen_core.i18n import t
from nexgen_core.marks import safe_mark as _safe_mark
from nexgen_core.marks import safe_text
from nexgen_core.paths import (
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

    register_plan_and_init(sub, cmd_plan, cmd_init)

    register_runtime(sub, cmd_runtime)

    p = sub.add_parser("import", help=t("Generate manifest stubs from a live CLI config (read-only, on stdout)"))
    p.add_argument("--from", dest="source", required=True,
                   choices=["claude", "claudecode", "claude-desktop", "codex", "antigravity", "opencode"],
                   help=t("The CLI whose live config to read"))
    p.add_argument("--dry-run", dest="dry_run", action="store_true",
                   help=t("Print to stdout only (the default; accepted for explicitness)"))
    p.add_argument("--apply", action="store_true",
                   help=t("Write the stubs into the manifest (backup + validation + rollback)"))
    p.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    p.set_defaults(func=cmd_import)
    p = sub.add_parser("guard", help=t("The recurring alignment cycle (never publishes)"))
    add_write_options(p)
    p.add_argument("--offline", "--allow-offline", dest="allow_offline", action="store_true")
    p.add_argument("--skip-mcp", action="store_true")
    p.set_defaults(func=cmd_sync, mode="guard")

    p = sub.add_parser("pull", help=t("Download the data without regenerating derived files"))
    add_write_options(p)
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
                   help=t("With --fix: list what it would change and write nothing"))
    p.add_argument("--check", action="store_true",
                   help=t("One line; exit 0 when something needs attention, 1 when nothing does"))
    p.set_defaults(func=cmd_doctor)


def _register_info(sub) -> None:
    """Stato e verbi interni invocati dai timer, non dalle persone."""
    p = sub.add_parser("info", aliases=["status"], help=t("Visual system status and architecture dashboard"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    p.add_argument("--all", action="store_true", help=t("List every skill, not only the third-party and the changed ones"))
    p.add_argument("--no-doctor", dest="no_doctor", action="store_true", help=t("With --json: skip the machine check, for a quick read"))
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
    add_write_options(p)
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
        if getattr(args, "mode", "apply") in ("guard", "pull"):
            from nexgen_core.cli.sync_preview import preview

            return preview(args, cmd_plan, _unusable_machine)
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
        return _sync_json(run, args.mode)
    res = run()
    for act in res.actions_taken:
        mark, text = _action_mark(act)
        print(f"  {mark} {text}")
    print(res.message)
    for line in _local_key_lines(args.mode):
        print(f"  {_safe_mark('!')} {line}")
    orca = _orca_line()
    if orca:
        print(f"  {_safe_mark('!')} {orca}")
    return res.exit_code


def _local_key_lines(mode: str) -> list[str]:
    """Bring the local chat bots' keys up to date. After the cycle: publishing the store takes the same lock."""
    if mode not in ("apply", "guard"):
        return []
    from nexgen_core import local_keys

    return local_keys.bring()


def _orca_line() -> str | None:
    """One line when this computer's Orca differs from `orca.yaml`; without the file Orca is not even asked."""
    from nexgen_core.orca_align import sync_line

    return sync_line(resolve_vault_data())


def _sync_json(run, mode: str = "") -> int:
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
    keys = _local_key_lines(mode)
    if keys:
        payload["local_keys"] = keys
    orca = _orca_line()
    if orca:
        payload["orca"] = orca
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
        from nexgen_core.cli.plan_view import print_plan

        print_plan(plan)
    if getattr(args, "check", False) and plan.drift:
        return 1
    return 0


def cmd_init(args) -> int:
    from nexgen_core import bootstrap
    from nexgen_core.memory import choice as memory_choice

    argv: list[str] = memory_choice.forwarded(args)
    if getattr(args, "check", False):
        # `init --check` used to drop the flag and run the real installation.
        argv.append("--check")
    for flag in ("local", "yes", "json", "advanced"):
        if getattr(args, flag, False):
            argv.append(f"--{flag}")
    if getattr(args, "root", None):
        argv.extend(["--root", args.root])
    return bootstrap.main(argv)


def cmd_doctor(args) -> int:
    from nexgen_core.doctor import Doctor, diagnose, render_report

    if getattr(args, "check", False):
        return _doctor_check(args)
    if getattr(args, "dry_run", False):
        if not getattr(args, "fix", False):
            return _refuse_dry_run(as_json=args.json)
        return _doctor_dry_run(*Doctor().preview_fix(), as_json=args.json)
    report = diagnose(summary=args.summary, fix=args.fix)
    return render_report(
        report,
        as_json=args.json,
        summary=args.summary,
        verbose=args.verbose,
        timings=getattr(args, "timings", False),
        strict=args.strict,
    )


def _doctor_check(args) -> int:
    """The precheck of a health round: only reads, and says whether a model is worth waking."""
    from nexgen_core.cli import machine_out
    from nexgen_core.doctor import diagnose

    if args.fix or args.dry_run:
        error = t("'--check' only reads: run it without '--fix' and '--dry-run'.")
        if args.json:
            machine_out.emit(machine_out.failure(error, "nexgen doctor --check"))
        else:
            print(error, file=sys.stderr)
        return 2
    report = diagnose(summary=True)
    broken, warnings = len(report.broken), len(report.warnings)
    dirty = bool(broken or warnings)
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "dirty": dirty, "fail": broken, "warn": warnings})
    else:
        print(t("{broken} to fix, {warnings} warnings", broken=broken, warnings=warnings))
    return 0 if dirty else 1


def _refuse_dry_run(*, as_json: bool) -> int:
    """A plain `doctor` only reads, so there is nothing to preview: say so instead of ignoring the option."""
    error = t("'--dry-run' previews '--fix': without it the doctor only reads, so there is nothing to preview.")
    remedy = t("Run 'nexgen doctor --fix --dry-run', or 'nexgen doctor' to read.")
    if as_json:
        from nexgen_core.cli import machine_out

        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(error, remedy, sep=chr(10), file=sys.stderr)
    return 2


def _doctor_dry_run(repairs: list[dict], remedies: list[dict], *, as_json: bool) -> int:
    """`nexgen doctor --fix --dry-run`: what `--fix` would change, listed and not written."""
    from nexgen_core.doctor import describe_repair

    if as_json:
        print(json.dumps({"ok": True, "changed": False, "dry_run": True, "repairs": repairs, "remedies": remedies},
                         ensure_ascii=False, indent=2))
        return 0
    if not repairs and not remedies:
        print(t("'--fix' would change nothing."))
        return 0
    for item in repairs:
        print(safe_text(describe_repair(item)))
    for item in remedies:
        print(safe_text(t("Automatic remedy for [{id}]: {message}", id=item["id"], message=item["message"])))
    print(t("Nothing was written. Run 'nexgen doctor --fix' to make these changes."))
    return 0


def cmd_update(args) -> int:
    from nexgen_core.updater import main as updater_main

    return updater_main(_all(args))


def cmd_upgrades(args) -> int:
    from nexgen_core.updater import EngineUpdater

    return EngineUpdater.main(["--check"])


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


def cmd_inventory(args) -> int:
    """What's actually on this machine, compared against what should be there."""
    from nexgen_core.tools.info import inventory_lines

    lines, code = inventory_lines()
    for line in lines:
        print(safe_text(line))
    return code


def cmd_info(args) -> int:
    """Renders the visual system dashboard, or its JSON with or without the machine check."""
    from nexgen_core.tools.info import quick_info_json, render_info
    as_json = getattr(args, "json", False)
    if as_json and getattr(args, "no_doctor", False):
        print(safe_text(quick_info_json()))
        return 0
    print(safe_text(render_info(as_json=as_json, show_all=getattr(args, "all", False))))
    return 0
