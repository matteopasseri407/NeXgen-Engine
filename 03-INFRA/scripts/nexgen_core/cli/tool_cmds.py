"""The tools: the real time, a folder to open, the browser.

These are small commands the engine ships because agents use them. Each
stays its own module: this is just the hook into the dispatcher.
"""
from __future__ import annotations

import argparse
import sys

from nexgen_core import apply_change
from nexgen_core.cli import machine_out, mcp_bot, switch
from nexgen_core.config import RUNTIMES
from nexgen_core.i18n import t


def _all(args) -> list[str]:
    """The arguments the dispatcher didn't recognize, in their original order."""
    return list(getattr(args, "passthrough", []) or [])


def _register_utilities(sub) -> None:
    """The small tools, which live on the top-level dispatcher."""
    p = sub.add_parser("tool", aliases=["tools"], help=t("Tools shipped with the engine"))
    tsub = p.add_subparsers(dest="tool_command", metavar="tool")

    q = tsub.add_parser("now", help=t("The trustworthy local time, with sync status"))
    q.add_argument("--format", choices=["json", "human", "shell"], default="json")
    q.add_argument("--json", action="store_true", help=t("Output in JSON"))
    q.add_argument("--human", action="store_true", help=t("Output human-readable"))
    q.add_argument("--shell", action="store_true", help=t("Output for shell eval"))
    q.set_defaults(func=cmd_now)

    q = tsub.add_parser("open", help=t("Open a folder in the system's file manager"))
    q.add_argument("path", help=t("Folder path to open"))
    q.set_defaults(func=cmd_open)

    _register_retired(tsub, RETIRED_TOOL_VERBS)

    _register_update_notifier(tsub)
    p.set_defaults(func=lambda a: _usage(p))


def _register_update_notifier(tsub) -> None:
    """A retired verb that stays as a no-op: shell hooks and boot tasks written by older engines still call it."""
    q = tsub.add_parser("update-notifier")
    q.retired = True
    # The flags those hooks pass: refusing them as typos would print an error at every shell start.
    for flag in ("--shell-check", "--boot", "--force"):
        q.add_argument(flag, action="store_true", help=argparse.SUPPRESS)
    q.set_defaults(func=lambda args: 0)


#: The verbs 4.0 removed, each with the one line that says what took its place. They stay registered so a habit,
#: a script or a hook written before the removal gets a sentence and exit 2 instead of "invalid choice".
RETIRED_VERBS: dict[str, str] = {
    "council": "The 'council' verb was removed in NeXgen Engine 4.0: use Orca for a council of bots.",
    "quota": "The 'quota' verb was removed in NeXgen Engine 4.0: Orca shows the provider quotas.",
    "models": "The 'models' verb was removed in NeXgen Engine 4.0: Orca lists the models.",
    "openclaw": "The 'openclaw' verb was removed in NeXgen Engine 4.0, and nothing replaces it: the engine no longer sets OpenClaw up, and still serves its MCP servers, skills and instructions on every sync.",
    "usage": "The 'usage' verb was removed in NeXgen Engine 4.0: Orca shows plan usage and spend.",
    "bootstrap-alerts": "The 'bootstrap-alerts' verb was removed in NeXgen Engine 4.0, and nothing replaces it: nothing called it.",
}


#: The same, for the verbs that lived under `nexgen tool`.
RETIRED_TOOL_VERBS: dict[str, str] = {
    "chrome": "The 'chrome' verb was removed: the browser now attaches to your own Chrome through the Playwright Extension (see docs/browser.md).",
    "quota": "The 'tool quota' verb was removed in NeXgen Engine 4.0: Orca shows the provider quotas.",
    "usage": "The 'tool usage' verb was removed in NeXgen Engine 4.0: Orca shows plan usage and spend.",
}


#: And for the one that lived under `nexgen mcp`.
RETIRED_MCP_VERBS: dict[str, str] = {
    "bridge": "The 'mcp bridge' verb was removed in NeXgen Engine 4.0, and nothing replaces it: each CLI starts its own MCP servers.",
}


def _register_retired_verbs(sub) -> None:
    """The verbs that are gone, each answering with its own line: same shape as the `update-notifier` stub.

    No `help`, so argparse keeps them out of the verb listing: `release` uses the same door when the maintainer
    tools are not registered. `help=argparse.SUPPRESS` would print `==SUPPRESS==` beside them instead.
    """
    _register_retired(sub, RETIRED_VERBS)


def _register_retired(sub, table: dict[str, str]) -> None:
    """One parser per retired verb of `table`, under whichever group it used to live in."""
    for verb in table:
        parser = sub.add_parser(verb)
        parser.retired = True  # answers when typed, left out of the choices a wrong verb is shown
        parser.add_argument("args", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
        parser.set_defaults(func=_retired_verb(verb, table))


def _retired_verb(verb: str, table: dict[str, str] | None = None):
    """A handler that says where the verb went, on stderr, and exits 2."""
    def run(_args) -> int:
        print(t((table or RETIRED_VERBS)[verb]), file=sys.stderr)
        return 2

    # Whatever an old script appends, the answer is where the verb went, not "unrecognized option".
    run.accepts_anything = True
    return run


def _register_mcp_block(sub) -> None:
    """`nexgen mcp`: the connectors, from adding one to judging what a CLI actually loads."""
    # `mcp` sta a livello top-level: è la superficie che rulesync ha reso
    # familiare e il piano chiede per nome (`nexgen mcp add`).
    m = sub.add_parser("mcp", help=t("Add and inspect MCP connectors"))
    msub = m.add_subparsers(dest="mcp_command", metavar="verb")

    _register_mcp_add(msub)
    _register_mcp_trials(msub)
    _register_mcp_inspection(msub)
    # Third-party updates: `update`, and the older `bump` kept as a hidden alias of it.
    from nexgen_core.cli.update_cmds import register_update

    register_update(msub, "mcp")
    _register_retired(msub, RETIRED_MCP_VERBS)


def _register_mcp_add(msub) -> None:
    """One server into the manifest: validated, atomic, with a backup beside it."""
    a = msub.add_parser("add", help=t("Add one server to the manifest: validated, atomic, with backup"))
    a.add_argument("name", help=t("Server name in the manifest"))
    a.add_argument("--targets", default="all",
                   help=t("Comma-separated CLIs ({names}) or 'all' (the default)", names=",".join(RUNTIMES)))
    a.add_argument("--command", dest="server_command",
                   help=t("Stdio command (e.g. npx); mutually exclusive with --url"))
    a.add_argument("--args", action="append", help=t("One argument per flag; repeatable. Use --args=-value for values starting with a dash"))
    a.add_argument("--url", help=t("http(s) URL of a streamable-http server; mutually exclusive with --command"))
    a.add_argument("--auth-env", dest="auth_env", help=t("Name of the env var carrying the bearer token (the manifest never stores the token)"))
    a.add_argument("--env", action="append", help=t("Environment entry KEY=VALUE for a stdio server; values must be ${VAR} references when secret-shaped"))
    a.add_argument("--lazy", action="store_true", help=t("Serve through the gateway (this is the default; accepted for older scripts)"))
    a.add_argument("--eager", action="store_true", help=t("Mount it directly in every CLI instead: for the few servers that must always be there"))
    a.add_argument("--readonly", action="store_true", help=t("Allowlist every tool of this (lazy) server as read-only"))
    a.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Print the stub instead of writing"))
    a.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    switch.add_no_sync(a)
    a.set_defaults(func=cmd_mcp_add)


def _register_mcp_trials(msub) -> None:
    """The trials: try a server here, list them, keep one, end one."""
    def _server_args(p):
        p.add_argument("name", help=t("Server name"))
        p.add_argument("--command", dest="server_command", help=t("Stdio command (e.g. npx); mutually exclusive with --url"))
        p.add_argument("--args", action="append", help=t("One argument per flag; repeatable. Use --args=-value for values starting with a dash"))
        p.add_argument("--url", help=t("http(s) URL of a streamable-http server; mutually exclusive with --command"))
        p.add_argument("--auth-env", dest="auth_env", help=t("Name of the env var carrying the bearer token"))
        p.add_argument("--env", action="append", help=t("Environment entry KEY=VALUE for a stdio server; secret-shaped values must be ${VAR} references"))
        p.add_argument("--targets", default="all", help=t("Comma-separated CLIs or 'all' (the default)"))
        p.add_argument("--readonly", action="store_true", help=t("Allowlist every tool of this server as read-only"))

    a = msub.add_parser("try", description=t("Try a server on this machine only: served by the gateway, not synced, gone by itself after --for hours"))
    _server_args(a)
    a.add_argument("--for", dest="hours", type=float, default=24.0, help=t("How many hours the trial lasts (default 24, at most 168)"))
    machine_out.add_write_options(a)
    a.set_defaults(func=mcp_bot.cmd_try)

    a = msub.add_parser("trials", description=t("Read-only: the servers on trial here and how long they have left"))
    a.set_defaults(func=lambda args: __import__("nexgen_core.mcp_trials", fromlist=["cmd_trials"]).cmd_trials())


def _register_mcp_inspection(msub) -> None:
    """Read-only views, and the two that start a backend to compare what a CLI serves."""
    from nexgen_core.mcp_placement import CLIS

    a = msub.add_parser("promote", description=t("Keep a trial: write it into the manifest, where it syncs to every machine"))
    a.add_argument("name")
    machine_out.add_write_options(a)
    a.set_defaults(func=mcp_bot.cmd_promote)

    a = msub.add_parser("drop", description=t("End a trial now"))
    a.add_argument("name")
    machine_out.add_write_options(a)
    a.set_defaults(func=mcp_bot.cmd_drop)

    a = msub.add_parser("list", description=t("Read-only: the servers per CLI as they would render now"))
    a.set_defaults(func=cmd_mcp_list)

    a = msub.add_parser("plan", help=t("Read-only: which server is mounted directly, behind the gateway, or absent, per CLI, and why"))
    a.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    a.add_argument("--inside", action="store_true",
                   help=t("Instead: the servers behind the gateway, one line each, with their use on this machine"))
    a.set_defaults(func=cmd_mcp_plan)

    a = msub.add_parser("exposure", help=t("Mount a server directly (eager) or serve it through the gateway (lazy)"))
    a.add_argument("name", help=t("Server name in the manifest"))
    a.add_argument("exposure", choices=["eager", "lazy"], help=t("eager or lazy"))
    machine_out.add_write_options(a)
    switch.add_no_sync(a)
    a.set_defaults(func=cmd_mcp_exposure)

    a = msub.add_parser("target", help=t("Turn one server on or off for one CLI, in the manifest"))
    a.add_argument("name", help=t("Server name in the manifest"))
    a.add_argument("--cli", required=True, choices=CLIS, help=t("The CLI to change"))
    a.add_argument("state", choices=["on", "off"], help=t("on or off"))
    a.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    a.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    switch.add_no_sync(a)
    a.set_defaults(func=cmd_mcp_target)

    a = msub.add_parser("remove", help=t("Remove one server from the manifest, with a backup"))
    a.add_argument("name", help=t("Server name in the manifest"))
    a.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    a.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    switch.add_no_sync(a)
    a.set_defaults(func=cmd_mcp_remove)

    a = msub.add_parser("check", description=t("Start each CLI's gateway as that CLI would and compare what it serves with the plan (starts the backends)"))
    a.add_argument("--cli", choices=CLIS, help=t("Only this CLI"))
    a.add_argument("--timeout", type=float, default=90.0, help=t("Seconds to wait for the gateway's index (backends are started to build it)"))
    a.add_argument("--direct", action="store_true", help=t("Instead: measure the directly mounted servers (tools and weight of what a CLI loads up front)"))
    a.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    a.add_argument("--max-seconds", dest="max_seconds", type=float, default=300.0,
                   help=t("With --json: the most the whole check may take (default 300 seconds)"))
    a.set_defaults(func=cmd_mcp_check)


def register(sub) -> None:
    _register_utilities(sub)
    _register_mcp_block(sub)
    _register_thirdparty(sub)
    _register_retired_verbs(sub)


def _register_thirdparty(sub) -> None:
    """What updates by itself, what waits for the owner, and what to type.

    Its own verb because the answer is not about one kind of thing: a third-party skill, an MCP
    server and a component inside a module are updated by three different paths, and the owner asked
    for one place that says which one applies to which item.
    """
    p = sub.add_parser("thirdparty", help=t("What updates by itself, what waits for you, and what to type"))
    psub = p.add_subparsers(dest="thirdparty_command", metavar="verb")

    q = psub.add_parser("status", help=t("One line per third-party item: pin, newest, policy and the command that moves it"))
    q.set_defaults(func=cmd_thirdparty_status)

    p.set_defaults(func=lambda a: _usage(p))


def _usage(parser) -> int:
    parser.print_help()
    return 0


def cmd_now(args) -> int:
    from nexgen_core.tools.now import main as now_main

    argv = []
    if getattr(args, "json", False):
        argv.append("--json")
    elif getattr(args, "human", False):
        argv.append("--human")
    elif getattr(args, "shell", False):
        argv.append("--shell")
    elif getattr(args, "format", None) and args.format != "json":
        argv.extend(["--format", args.format])
    argv.extend(_all(args))
    return now_main(argv)


def cmd_open(args) -> int:
    from nexgen_core.tools.open_folder import main as open_main

    argv = [args.path] if getattr(args, "path", None) else []
    argv.extend(_all(args))
    return open_main(argv)


def cmd_thirdparty_status(args) -> int:
    from nexgen_core import thirdparty_status

    return thirdparty_status.main()


def cmd_mcp_add(args) -> int:
    from nexgen_core.mcp_add import add_server

    if getattr(args, "eager", False) and getattr(args, "lazy", False):
        print(t("--eager and --lazy contradict each other: pick one (lazy is the default)"))
        return 2

    dry = getattr(args, "dry_run", False)
    code, message = add_server(
        args.name,
        args.targets,
        command=getattr(args, "server_command", None),
        args=list(args.args or []),
        url=getattr(args, "url", None),
        auth_env=getattr(args, "auth_env", None),
        env_pairs=list(args.env or []),
        lazy=not getattr(args, "eager", False),
        readonly=getattr(args, "readonly", False),
        dry_run=dry,
    )
    listed = [name.strip() for name in str(args.targets or "all").split(",") if name.strip()]
    only = listed[0] if len(listed) == 1 and listed[0] != "all" else None
    # In a preview `changed` means "would change", as it does for `mcp remove` and the skill commands.
    payload = {"name": args.name, "changed": True, "dry_run": dry, "message": message} if code == 0 else None
    return switch.settle(
        args, code, message, payload, lambda: apply_change.align_mcp(only),
        what=t("the connectors of {who}", who=only or t("every assistant")),
        error_remedy=t("Fix what the message says, then run the same command again; 'nexgen doctor' checks the rest."),
    )


def cmd_mcp_plan(args) -> int:
    from nexgen_core import mcp_inside, mcp_plan

    view = mcp_inside if getattr(args, "inside", False) else mcp_plan
    return view.main(as_json=getattr(args, "json", False))


def cmd_mcp_exposure(args) -> int:
    from nexgen_core.mcp_exposure import set_server_exposure

    code, message, payload = set_server_exposure(args.name, args.exposure, dry_run=getattr(args, "dry_run", False))
    return switch.settle(
        args, code, message, payload, lambda: apply_change.align_mcp(None),
        what=t("the connectors of every assistant"),
        error_remedy=t("See the server names with 'nexgen mcp plan', then run the command again."),
    )


def cmd_mcp_target(args) -> int:
    from nexgen_core.mcp_add import set_server_target

    code, message, payload = set_server_target(
        args.name, args.cli, args.state == "on",
        dry_run=getattr(args, "dry_run", False),
    )
    return switch.settle(
        args, code, message, payload, lambda: apply_change.align_mcp(args.cli),
        what=t("the connectors of {who}", who=args.cli),
        error_remedy=t("See the server names with 'nexgen mcp plan', then run the command again."),
    )


def cmd_mcp_remove(args) -> int:
    from nexgen_core.mcp_add import remove_server

    code, message, payload = remove_server(args.name, dry_run=getattr(args, "dry_run", False))
    return switch.settle(
        args, code, message, payload, lambda: apply_change.align_mcp(None),
        what=t("the connectors of every assistant"),
        error_remedy=t("See the server names with 'nexgen mcp plan', then run the command again."),
    )


def cmd_mcp_check(args) -> int:
    from nexgen_core import mcp_check

    clis = (args.cli,) if getattr(args, "cli", None) else mcp_check.CLIS
    if getattr(args, "json", False):
        return mcp_bot.check_json(args, clis)
    if getattr(args, "direct", False):
        return mcp_check.main_direct(clis, timeout=min(getattr(args, "timeout", 90.0), 60.0))
    return mcp_check.main(clis, timeout=getattr(args, "timeout", 90.0))


def cmd_mcp_list(args) -> int:
    from nexgen_core.renderer_cli import cmd_inventory

    return cmd_inventory()
