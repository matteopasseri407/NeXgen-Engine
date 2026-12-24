"""The verb `nexgen orca clean`: the end-of-work cleanup, from a chat on a phone.

One job: print what was left behind (finished workspaces, orphaned helpers, programs left
running, idle terminals, missing project folders) as short lines or one JSON object, and remove only what the options
ask for. Without `--apply` nothing is written.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

from nexgen_core import (
    clean_keep,
    leftover_programs,
    orca_clean,
    orca_leftovers,
    orca_workspaces,
    orphan_helper_names,
    orphan_helpers,
    process_activity,
    process_table,
)
from nexgen_core.checks.orca_checks import _binary
from nexgen_core.cli import machine_out
from nexgen_core.folder_users import Unreadable
from nexgen_core.i18n import t


@dataclass
class Table:
    """Everything one run found, or did."""

    orca: bool
    workspaces: list = field(default_factory=list)
    helpers: list = field(default_factory=list)
    programs: list = field(default_factory=list)
    terminals: list = field(default_factory=list)
    projects: list = field(default_factory=list)
    stale: list = field(default_factory=list)
    silent: str = ""  #: why Orca did not answer
    blind: str = ""  #: why the processes could not be listed

    def payload(self) -> dict:
        done = any(w.verdict == "removed" for w in self.workspaces) \
            or any(h.verdict in ("closed", "forced") for h in self.helpers) \
            or any(x.verdict == "closed" for x in self.terminals) \
            or any(p.verdict in ("closed", "forced") for p in self.programs)
        return {"changed": done, "fetch_failed": self.stale, "workspaces": [w.to_dict() for w in self.workspaces],
                "helpers": [h.to_dict() for h in self.helpers],
                "programs": [p.to_dict() for p in self.programs], "terminals": [x.to_dict() for x in self.terminals],
                "projects": [p.to_dict() for p in self.projects], "processes_unreadable": self.blind}

    def failed(self) -> bool:
        return any(w.verdict == "refused" for w in self.workspaces) \
            or any(h.verdict == "still running" for h in self.helpers) \
            or any(x.verdict == "refused" for x in self.terminals) \
            or any(p.verdict == "still running" for p in self.programs)


def _programs(found: Table, binary: str | None, keep: tuple[str, ...], applying: bool) -> None:
    try:
        entries, used = process_activity.view()
        found.programs = leftover_programs.find(entries, used, lambda: leftover_programs.spaces_of(binary), keep)
        if applying:
            leftover_programs.close(found.programs, keep)
    except Unreadable as exc:
        found.blind = str(exc)


def collect(binary: str | None, into: str | None, applying: bool, closing: bool) -> Table:
    """Helpers first: one of them may be what keeps a finished workspace in use."""
    found = Table(orca=binary is not None)
    keep = clean_keep.load()
    try:
        # A headless test browser with a throwaway profile is judged with the programs, by their stricter rules.
        found.helpers = [h for h in orphan_helpers.find(process_table.running(), keep)
                         if not (h.kind == "browser" and leftover_programs.temp_profile(h.words))]
        orphan_helper_names.name(found.helpers)
        if applying and found.helpers:
            orphan_helpers.close(found.helpers, keep)
    except Unreadable as exc:
        found.blind = str(exc)
    _programs(found, binary, keep, applying)
    if binary is None:
        return found
    try:
        if applying:
            found.workspaces, found.stale = orca_clean.apply(binary, into, keep)
        else:
            found.workspaces = orca_clean.survey(binary, into, keep=keep)
        found.terminals = orca_leftovers.idle_terminals(binary, keep)
        if applying and closing:
            orca_leftovers.close(binary, found.terminals)
        found.projects = orca_leftovers.missing_projects(binary, keep)
    except orca_workspaces.OrcaSilent as exc:
        found.silent = str(exc)
    return found


def _line(item) -> str:
    branch = f" ({item.branch})" if item.branch and item.branch.rsplit("/", 1)[-1] != item.name else ""
    line = f"- {item.name}{branch}: {item.reason}"
    if item.shells and item.verdict in ("removable", "removed"):
        line += t("; its {count} plain terminal(s) close with it", count=item.shells)
    return line


def _print_workspaces(results) -> None:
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


def _print_helpers(found: Table) -> None:
    if found.blind:
        print("\n" + t("the running processes could not be checked: {why}", why=found.blind))
    if not found.helpers:
        return
    print("\n" + t("Orphaned helpers (their session is over)"))
    for line in _helper_lines(found.helpers):
        print(line)


#: Past this many of one kind, the kind gets one line instead of one line each.
LISTED_PER_KIND = 5


def _helper_lines(helpers: list) -> list[str]:
    """One line per helper (kind, server, age, pid), or one per kind when they are many; never a command line."""
    words = {"orphan": "", "closed": t("closed"), "forced": t("closed by force"),
             "still running": t("still running")}
    kinds = {"bridge": t("MCP bridge"), "server": t("MCP server"), "browser": t("headless browser")}
    many = {"bridge": "{count} orphaned MCP bridges, the oldest {minutes} minutes old",
            "server": "{count} orphaned MCP servers, the oldest {minutes} minutes old",
            "browser": "{count} orphaned headless browsers, the oldest {minutes} minutes old"}
    lines = []
    for kind, title in kinds.items():
        group = [h for h in helpers if h.kind == kind]
        if len(group) > LISTED_PER_KIND:
            said = ", ".join(f"{words[v]}: {sum(h.verdict == v for h in group)}"
                             for v in words if words[v] and any(h.verdict == v for h in group))
            lines.append("- " + t(many[kind], count=len(group), minutes=max(h.minutes for h in group))
                         + (f" [{said}]" if said else ""))
            continue
        for helper in group:
            said = f" [{words[helper.verdict]}]" if words[helper.verdict] else ""
            named = f" {helper.server}" if helper.server else ""
            lines.append(f"- {title}{named}, " + t("{minutes} min", minutes=helper.minutes) + f", pid {helper.pid}{said}")
    return lines


def _print_programs(programs: list) -> None:
    if not programs:
        return
    words = {"closable": t("can be closed"), "closed": t("closed"), "forced": t("closed by force"),
             "still running": t("still running")}
    print("\n" + t("Programs left running (who started them is over)"))
    for program in programs:
        where = f" ({program.space})" if program.space else ""
        said = program.reason if program.verdict == "keep" else words[program.verdict]
        print(f"- {program.name}{where}, " + t("{minutes} min", minutes=program.minutes)
              + f", pid {program.pid}: {said}")


def _print_leftovers(found: Table) -> None:
    if found.terminals:
        print("\n" + t("Terminals idle for more than a day"))
        for terminal in found.terminals:
            said = {"closed": f" [{t('closed')}]", "refused": f" [{terminal.reason}]"}.get(terminal.verdict, "")
            print(f"- {terminal.title}, {terminal.hours} h ({terminal.path}){said}")
    if found.projects:
        print("\n" + t("Projects whose folder is gone (remove them yourself)"))
        for project in found.projects:
            print(f"- {project.name} ({project.path}): {project.command}")


def _print(found: Table, applying: bool, closing: bool) -> None:
    if not found.orca:
        print(t("Orca is not installed here, so there are no workspaces to tidy."))
    elif found.silent:
        print(f"{found.silent}\n" + t("Open Orca on this computer, then run 'nexgen orca clean' again."))
    if found.workspaces or (found.orca and not found.silent):
        _print_workspaces(found.workspaces)
    _print_helpers(found)
    _print_programs(found.programs)
    _print_leftovers(found)
    if not applying and (found.helpers or any(p.verdict == "closable" for p in found.programs) or any(r.verdict == "removable" for r in found.workspaces)):
        print("\n" + t("Nothing was removed. To remove those that can go: nexgen orca clean --apply"))
    if found.terminals and not (applying and closing):
        print("\n" + t("Idle terminals are only reported. To close them: nexgen orca clean --apply --terminals"))
    if found.stale:
        print("\n" + t("git fetch failed, so the comparison used what was already downloaded."))


def _check(binary: str | None, args) -> int:
    """0 when `--apply`, with these options, would remove something; 1 when it would not."""
    found = collect(binary, args.into, False, False)
    counts = {"workspaces": sum(w.verdict == "removable" for w in found.workspaces),
              "helpers": len(found.helpers),
              "programs": sum(p.verdict == "closable" for p in found.programs), "terminals": len(found.terminals), "projects": len(found.projects)}
    dirty = bool(counts["workspaces"] or counts["helpers"] or counts["programs"] or (args.terminals and counts["terminals"]))
    if args.json:
        machine_out.emit({"ok": True, "changed": False, "dirty": dirty, "counts": counts, "orca_silent": found.silent})
    else:
        print(t("workspaces {workspaces}, helpers {helpers}, programs {programs}, idle terminals {terminals}, "
                "missing projects {projects}",
                **counts))
    return 0 if dirty else 1


def _unreadable_keep_list(exc: OSError, args) -> int:
    """The keep list is there but cannot be read: nothing may be touched."""
    error = t("The keep list could not be read: {why}", why=exc)
    remedy = t("Fix {path}, then run 'nexgen orca clean' again.", path=clean_keep.keep_file())
    if args.json:
        machine_out.emit(machine_out.failure(error, remedy))
    else:
        print(f"{error}\n{remedy}")
    return 2


def _unattended(binary: str | None, args) -> int:
    """`--apply` as an automation's precheck: 1 and silent when all is well, 0 when something would not close."""
    try:
        found = collect(binary, args.into, True, args.terminals)
    except OSError as exc:
        _unreadable_keep_list(exc, args)
        return 0
    if not (found.silent or found.failed()):
        return 1
    if args.json:
        machine_out.emit({**found.payload(), "ok": False, "applied": True})
    else:
        _print(found, True, args.terminals)
    return 0


def cmd_orca_clean(args) -> int:
    """List what was left behind; with `--apply`, remove what can go."""
    binary = _binary()
    applying = args.apply and not args.dry_run
    if args.unattended:
        if applying:
            return _unattended(binary, args)
        print(t("'--unattended' goes with '--apply': nexgen orca clean --apply --unattended"), file=sys.stderr)
        return 2
    try:
        if args.check:
            return _check(binary, args)
        found = collect(binary, args.into, applying, args.terminals)
    except OSError as exc:
        return _unreadable_keep_list(exc, args)
    code = 1 if found.silent or found.failed() else 0
    if not args.json:
        _print(found, applying, args.terminals)
        return code
    payload = {**found.payload(), "applied": applying}
    if not found.orca:
        payload["message"] = t("Orca is not installed here, so there are no workspaces to tidy.")
    if found.silent:
        error, remedy = found.silent, t("Open Orca on this computer, then run 'nexgen orca clean' again.")
    else:
        error = t("Not everything could be removed.")
        remedy = t("Read the reason of each refused entry, then run 'nexgen orca clean' again.")
    return machine_out.finish(code, payload, error=error, remedy=remedy)


def register(orca_verbs) -> None:
    q = orca_verbs.add_parser("clean", help=t("List what was left behind after the work; --apply removes it"))
    how = q.add_mutually_exclusive_group()
    how.add_argument("--apply", action="store_true",
                     help=t("Remove the safe workspaces and close what finished work left running"))
    how.add_argument("--check", action="store_true",
                     help=t("One line; exit 0 when there is something to remove, 1 when there is nothing"))
    q.add_argument("--unattended", action="store_true",
                   help=t("With --apply, for an automation's precheck: silent, exit 1 when all is well, "
                          "0 when something would not close"))
    q.add_argument("--terminals", action="store_true",
                   help=t("With --apply, also close the terminals idle for more than a day"))
    q.add_argument("--into", metavar="REF",
                   help=t("The integration branch to compare with (default: origin/developer, else the default branch)"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_orca_clean)
