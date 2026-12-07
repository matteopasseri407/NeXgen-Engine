"""The verbs that act on memory.

Memory is the Vault, so they stay under the name `vault`: `nexgen vault
push`, `nexgen vault map`. The invariant tying the name to what the command
acts on survives as a namespace, without a second binary.
"""
from __future__ import annotations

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
    q.add_argument("--yes", action="store_true", help=t("Apply without asking (it never asks; accepted so a bot can say it)"))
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

    q = vsub.add_parser("quarantine", description=t("Inspect or clean up quarantine branches"))
    q.add_argument("--diff", metavar="BRANCH", help=t("Show diff against main for a quarantine branch"))
    q.add_argument("--delete", metavar="BRANCH", help=t("Delete a reconciled quarantine branch"))
    q.set_defaults(func=cmd_quarantine)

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


def _pending_files(files: list[str] | None) -> list[str]:
    """The Vault paths git says have changes, optionally only among `files`."""
    from nexgen_core.git_ops import run_git
    from nexgen_core.paths import resolve_vault_data

    done = run_git(resolve_vault_data(), "status", "--porcelain", *(["--", *files] if files else []))
    return [line[3:].strip() for line in done.stdout.splitlines() if line.strip()]


def cmd_push(args) -> int:
    from nexgen_core.cli import machine_out
    from nexgen_core.publisher import Publisher

    files = args.files or None
    as_json = getattr(args, "json", False)
    if getattr(args, "dry_run", False):
        pending = _pending_files(files)
        if as_json:
            machine_out.emit({"ok": True, "changed": False, "dry_run": True, "would_publish": pending})
        elif pending:
            print(t("Would publish {count} file(s):", count=len(pending)))
            print("\n".join(f"  {name}" for name in pending))
        else:
            print(t("Nothing to publish: the Vault has no unsaved changes."))
        return 0
    before = _pending_files(files) if as_json else []
    code, msg = Publisher().publish(message=args.message, files=files)
    if not as_json:
        print(msg)
        return code
    return machine_out.finish(
        code, {"changed": code == 0 and bool(before), "published": before if code == 0 else [], "message": msg},
        remedy=t("Run 'nexgen doctor' to see what blocks the Vault, then run 'nexgen vault push' again."),
    )


def cmd_groom(args) -> int:
    from nexgen_core.cli import machine_out
    from nexgen_core.tools.vault_groom import main as groom_main

    mode = getattr(args, "mode", None)
    if getattr(args, "dry_run", False):
        mode = "preview"
    argv = [mode] if mode and mode != "preview" else []
    argv.extend(_all(args))
    if not getattr(args, "json", False):
        return groom_main(argv)
    before = _head()
    def _run_groom() -> int:
        try:
            return groom_main(argv)
        except Exception as exc:  # noqa: BLE001 - --json always prints one JSON failure object instead of crashing
            import sys
            print(str(exc), file=sys.stderr)
            return 1

    code, out, err = machine_out.run_quietly(_run_groom)
    err_lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
    error_line = err_lines[-1] if err_lines else machine_out.first_line(out)
    payload = {"mode": mode or "preview", "changed": _head() != before, "output": out.splitlines()}
    return machine_out.finish(
        code, payload, error=error_line,
        remedy=t("Run 'nexgen vault groom' to preview what it would do, and 'nexgen doctor' if it still fails."),
    )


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


def cmd_quarantine(args) -> int:
    from nexgen_core.git_ops import list_quarantine_branches, run_git
    from nexgen_core.paths import resolve_vault_data

    vault_data = resolve_vault_data()
    diff_branch = getattr(args, "diff", None)
    delete_branch = getattr(args, "delete", None)

    if delete_branch:
        if not delete_branch.startswith("quarantine/"):
            print(t("Refusing to delete '{branch}': only quarantine/* branches can be deleted with this command.", branch=delete_branch))
            return 1
        r = run_git(vault_data, "branch", "-D", delete_branch)
        if r.returncode == 0:
            print(t("Deleted quarantine branch {branch}", branch=delete_branch))
            return 0
        print(t("Error deleting branch {branch}: {error}", branch=delete_branch, error=r.stderr.strip()))
        return 1

    if diff_branch:
        r = run_git(vault_data, "diff", f"main..{diff_branch}")
        if r.returncode == 0:
            print(r.stdout)
            return 0
        print(t("Error getting diff for {branch}: {error}", branch=diff_branch, error=r.stderr.strip()))
        return 1

    branches = list_quarantine_branches(vault_data)
    if not branches:
        print(t("No quarantine branches in the Vault."))
        return 0
    print(t("Quarantine branches ({count}):", count=len(branches)))
    for b in branches:
        print(f"  - {b}")
    print("\nTo view diff: nexgen vault quarantine --diff <branch>")
    print("To delete after reconciliation: nexgen vault quarantine --delete <branch>")
    return 0

