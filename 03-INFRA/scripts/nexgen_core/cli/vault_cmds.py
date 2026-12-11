"""The verbs that act on memory.

Memory is the Vault, so they stay under the name `vault`: `nexgen vault
push`, `nexgen vault map`. The invariant tying the name to what the command
acts on survives as a namespace, without a second binary.
"""
from __future__ import annotations

from nexgen_core.cli import quarantine_cmds, unsaved_cmds
from nexgen_core.cli.quarantine_cmds import cmd_quarantine  # noqa: F401 - the name callers always used
from nexgen_core.i18n import t


def _all(args) -> list[str]:
    """The arguments the dispatcher didn't recognize, in their original order."""
    return list(getattr(args, "passthrough", []) or [])


def register(sub) -> None:
    p = sub.add_parser("vault", help=t("Commands on memory (the Vault)"))
    vsub = p.add_subparsers(dest="vault_command", metavar="verb")

    # `publish` is the old name of `push`: a second parser with no help, so it works and is not listed.
    for verb, listed in (("push", True), ("publish", False)):
        q = vsub.add_parser(verb, **({"help": t("Publish the durable work")} if listed else {}))
        q.add_argument("-m", "--message", default="update: vault sync", help=t("Commit message"))
        q.add_argument("files", nargs="*", help=t("Specific files to publish"))
        q.add_argument("--dry-run", dest="dry_run", action="store_true",
                       help=t("List what would be published, publish nothing"))
        q.add_argument("--json", action="store_true", help=t("Output in JSON format: one object saying what changed"))
        q.set_defaults(func=cmd_push)

    q = vsub.add_parser("groom", help=t("Consolidate notes: preview by default, apply with confirmation"))
    q.add_argument("mode", nargs="?", choices=["preview", "apply"], default="preview",
                   help=t("Preview proposed changes (default) or apply them"))
    q.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Preview only, even with 'apply'"))
    q.add_argument("--yes", action="store_true", help=t("With 'apply': stands for the typed 'yes' and runs the saved preview, so nothing is asked"))
    q.add_argument("--proposal", metavar="ID", help=t("With 'apply': the saved preview to run (default: the last one)"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format: one object saying what changed"))
    q.set_defaults(func=cmd_groom)

    q = vsub.add_parser("map", help=t("Map the structure of the notes"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.add_argument("--check", action="store_true", help=t("One-line summary check for doctor/CI"))
    q.add_argument("--context", default=None, metavar="NOTE",
                   help=t("The neighbourhood of one note instead of the whole map"))
    q.add_argument("--hops", type=int, default=2, help=t("Graph distance for --context"))
    q.add_argument("--max-nodes", dest="max_nodes", type=int, default=10, help=t("Maximum neighbours for --context"))
    q.set_defaults(func=cmd_map)

    q = vsub.add_parser("lifecycle", description=t("Analyze notes' freshness and lifecycle"))
    q.add_argument("--limit", type=int, default=15, help=t("Maximum rows per section"))
    q.add_argument("--stale-days", type=int, default=60, help=t("Days before a note is considered stale"))
    q.add_argument("--large-lines", type=int, default=150, help=t("Lines before a note is considered large"))
    q.set_defaults(func=cmd_lifecycle)

    # `tidy` is run by the nightly automation, not typed by a person: no help line, so it stays off the page.
    q = vsub.add_parser("tidy")
    q.add_argument("--check", action="store_true",
                   help=t("Report whether there is anything to tidy, without a model"))
    q.add_argument("--dry-run", action="store_true", help=t("Propose only, change nothing"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.add_argument("--config", metavar="PATH", help=t("Read this config file instead of the Vault's"))
    q.set_defaults(func=cmd_tidy)

    quarantine_cmds.register(vsub)
    unsaved_cmds.register(vsub)

    p.set_defaults(func=lambda args: _usage(p))

    # `publish` also stays top-level: it's the verb the previous release
    # exposed, and already-installed machines invoke it that way.
    q = sub.add_parser("publish", help=t("Publish the durable work (alias for 'vault push')"))
    q.add_argument("-m", "--message", default="update: vault sync")
    q.add_argument("files", nargs="*")
    q.add_argument("--dry-run", dest="dry_run", action="store_true")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_push)


def _usage(parser) -> int:
    parser.print_help()
    return 0


def _pending_files(files: list[str] | None) -> dict[str, str]:
    """The Vault paths git says have changes (optionally only among `files`), with their status letters."""
    from nexgen_core.git_ops_state import pending_changes
    from nexgen_core.paths import resolve_vault_data

    return pending_changes(resolve_vault_data(), files)


def _on_a_remote() -> bool:
    """Whether the Vault's current commit is on a remote: only then was anything published."""
    from nexgen_core.git_ops import run_git
    from nexgen_core.paths import resolve_vault_data

    return bool(run_git(resolve_vault_data(), "branch", "-r", "--contains", "HEAD").stdout.strip())


def _preview_push(files: list[str] | None, as_json: bool) -> int:
    """Say what a push would send and what it would leave here, and change nothing."""
    from nexgen_core.cli import machine_out
    from nexgen_core.git_ops_state import sent_without_names

    pending = _pending_files(files)
    sent = [path for path, status in pending.items() if files or sent_without_names(path, status)]
    stay = [path for path in pending if path not in sent]
    if as_json:
        extra = {"would_stay": stay} if stay else {}
        machine_out.emit({"ok": True, "changed": False, "dry_run": True, "would_publish": sent, **extra})
        return 0
    if not pending:
        print(t("Nothing to publish: the Vault has no unsaved changes."))
    if sent:
        print(t("Would publish {count} file(s):", count=len(sent)))
        print("\n".join(f"  {name}" for name in sent))
    if stay:
        print(t("Would stay here, publish by name ({count}):", count=len(stay)))
        print("\n".join(f"  {name}" for name in stay))
    return 0


def cmd_push(args) -> int:
    from nexgen_core.cli import machine_out
    from nexgen_core.publisher import Publisher

    files = args.files or None
    as_json = getattr(args, "json", False)
    if getattr(args, "dry_run", False):
        return _preview_push(files, as_json)
    before = _pending_files(files) if as_json else {}
    head = _head() if as_json else ""
    code, msg = Publisher().publish(message=args.message, files=files)
    if not as_json:
        print(msg)
        return code
    after = _pending_files(files)
    sent = [path for path in before if path not in after] if _on_a_remote() else []
    return machine_out.finish(
        code, {"changed": _head() != head, "published": sent, "message": msg},
        error=msg,
        remedy=t("Run 'nexgen doctor' to see what blocks the Vault, then run 'nexgen vault push' again."),
    )


def cmd_groom(args) -> int:
    from nexgen_core.cli import machine_out
    from nexgen_core.tools.vault_groom import main as groom_main
    from nexgen_core.vault import proposals
    from nexgen_core.vault.audit import EXIT_STALE

    mode = getattr(args, "mode", None)
    if getattr(args, "dry_run", False):
        mode = "preview"
    argv = [mode] if mode and mode != "preview" else []
    confirmed = mode == "apply" and getattr(args, "yes", False)
    if confirmed:
        argv.append("--yes")
    if mode == "apply" and getattr(args, "proposal", None) is not None:
        argv.extend(["--proposal", args.proposal])
    argv.extend(_all(args))
    if not getattr(args, "json", False):
        return groom_main(argv)
    before = _head()
    code, out, err = machine_out.run_quietly(lambda: groom_main(argv))
    error_line = machine_out.first_line(err, out)
    payload = {"mode": mode or "preview", "changed": _head() != before, "output": out.splitlines()}
    if code == 0 and payload["mode"] == "preview":
        saved = proposals.latest_id(proposals.state_dir())
        if saved:
            payload["proposal"] = saved
    remedy = t("Run 'nexgen vault groom' to preview what it would do, and 'nexgen doctor' if it still fails.")
    if mode == "apply" and code == EXIT_STALE:
        remedy = t("Run 'nexgen vault groom --json', show it to the person, then after a yes run: nexgen vault groom apply --yes --proposal <id> --json")
    elif mode == "apply" and not confirmed:
        remedy = t("After the person's yes, run: nexgen vault groom apply --yes --json")
    return machine_out.finish(code, payload, error=error_line, remedy=remedy)


def _head() -> str:
    """The Vault's current commit, to tell whether a command moved it."""
    from nexgen_core.git_ops import run_git
    from nexgen_core.paths import resolve_vault_data

    return run_git(resolve_vault_data(), "rev-parse", "HEAD").stdout.strip()


def cmd_map(args) -> int:
    from nexgen_core.tools.vault_map import main as map_main

    argv = []
    if getattr(args, "json", False):
        argv.append("--json")
    if getattr(args, "check", False):
        argv.append("--check")
    if getattr(args, "context", None):
        argv.extend(["--context", args.context])
        argv.extend(["--hops", str(getattr(args, "hops", 2) or 2)])
        argv.extend(["--max-nodes", str(getattr(args, "max_nodes", 10) or 10)])
    argv.extend(_all(args))
    return map_main(argv)


def cmd_lifecycle(args) -> int:
    from nexgen_core.tools.vault_lifecycle_audit import main as lifecycle_main

    argv = []
    if getattr(args, "limit", None) is not None:
        argv.extend(["--limit", str(args.limit)])
    if getattr(args, "stale_days", None) is not None:
        argv.extend(["--stale-days", str(args.stale_days)])
    if getattr(args, "large_lines", None) is not None:
        argv.extend(["--large-lines", str(args.large_lines)])
    argv.extend(_all(args))
    return lifecycle_main(argv)


def cmd_tidy(args) -> int:
    from nexgen_core.vault.tidy import main as tidy_main

    argv = []
    for flag in ("check", "dry_run", "json"):
        if getattr(args, flag, False):
            argv.append("--" + flag.replace("_", "-"))
    if getattr(args, "config", None):
        argv.extend(["--config", args.config])
    argv.extend(_all(args))
    return tidy_main(argv)
