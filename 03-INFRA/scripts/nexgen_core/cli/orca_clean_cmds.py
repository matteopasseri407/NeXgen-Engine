"""The verb `nexgen orca clean`: tidy away the finished workspaces, from a chat on a phone.

One job: print the verdicts `orca_clean` reaches, as short lines or one JSON object,
and remove only when `--apply` asks for it. Without it nothing is written.
"""
from __future__ import annotations

from nexgen_core import orca_clean, orca_workspaces
from nexgen_core.checks.orca_checks import _binary
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def _line(item) -> str:
    branch = f" ({item.branch})" if item.branch and item.branch.rsplit("/", 1)[-1] != item.name else ""
    line = f"- {item.name}{branch}: {item.reason}"
    if item.shells and item.verdict in ("removable", "removed"):
        line += t("; its {count} plain terminal(s) close with it", count=item.shells)
    return line


def _print(results, applying: bool) -> None:
    groups = (("removed", t("Removed")), ("refused", t("Orca refused")),
              ("removable", t("Can be removed")), ("keep", t("Staying")))
    counts = ", ".join(f"{title}: {sum(r.verdict == verdict for r in results)}" for verdict, title in groups
                       if any(r.verdict == verdict for r in results))
    print(counts or t("Orca lists no workspace here."))
    for verdict, title in groups:
        found = [r for r in results if r.verdict == verdict]
        if found:
            print(f"\n{title}")
            for item in found:
                print(_line(item))
    if any(r.verdict == "removed" for r in results):
        print("\n" + t("Their branches are all still there."))
    if not applying and any(r.verdict == "removable" for r in results):
        print("\n" + t("Nothing was removed. To remove those that can go: nexgen orca clean --apply"))


def cmd_orca_clean(args) -> int:
    """List what can go and what stays; with `--apply`, remove what can go."""
    binary = _binary()
    applying = args.apply and not args.dry_run
    if binary is None:
        message = t("Orca is not installed here, so there are no workspaces to tidy.")
        if args.json:
            return machine_out.finish(0, {"changed": False, "workspaces": [], "message": message})
        print(message)
        return 0
    try:
        if applying:
            results, stale = orca_clean.apply(binary, args.into)
        else:
            results, stale = orca_clean.survey(binary, args.into), []
    except orca_workspaces.OrcaSilent as exc:
        remedy = t("Open Orca on this computer, then run 'nexgen orca clean' again.")
        if args.json:
            machine_out.emit(machine_out.failure(str(exc), remedy))
        else:
            print(f"{exc}\n{remedy}")
        return 1
    code = 1 if any(r.verdict == "refused" for r in results) else 0
    if args.json:
        return machine_out.finish(
            code, {"changed": any(r.verdict == "removed" for r in results), "applied": applying,
                   "fetch_failed": stale, "workspaces": [r.to_dict() for r in results]},
            error=t("Orca did not remove every workspace."),
            remedy=t("Read the reason of each refused entry, then run 'nexgen orca clean' again."))
    _print(results, applying)
    if stale:
        print("\n" + t("git fetch failed, so the comparison used what was already downloaded."))
    return code


def register(orca_verbs) -> None:
    q = orca_verbs.add_parser("clean", help=t("List the finished workspaces that can go; --apply removes them"))
    q.add_argument("--apply", action="store_true", help=t("Remove the workspaces that are safe to remove, one at a time"))
    q.add_argument("--into", metavar="REF",
                   help=t("The integration branch to compare with (default: origin/developer, else the default branch)"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_orca_clean)
