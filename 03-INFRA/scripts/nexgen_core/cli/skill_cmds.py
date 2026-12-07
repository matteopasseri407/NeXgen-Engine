"""The verbs on skills: find one when you need it, and materialize all of them.

Finding and showing a skill on demand is what makes lazy loading usable: if
a capability exists but can't be searched, it might as well not exist.
"""
from __future__ import annotations

import json

from nexgen_core import apply_change
from nexgen_core.cli import switch
from nexgen_core.config import SKILL_TARGETS
from nexgen_core.i18n import t


def register(sub) -> None:
    # `skills` too: `nexgen info` and the docs have always said `skills bump`.
    p = sub.add_parser("skill", aliases=["skills"], help=t("Find, show, and materialize skills"))
    ssub = p.add_subparsers(dest="skill_command", metavar="verb")

    q = ssub.add_parser("list", help=t("List the managed skills"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.set_defaults(func=cmd_skill_list)

    q = ssub.add_parser("target", help=t("Turn one skill on or off for one CLI, in the skills manifest"))
    q.add_argument("name", help=t("Skill name in the manifest"))
    q.add_argument("--cli", required=True, choices=sorted(SKILL_TARGETS), help=t("The CLI to change"))
    q.add_argument("state", choices=["on", "off"], help=t("on or off"))
    q.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    q.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    switch.add_no_sync(q)
    q.set_defaults(func=cmd_skill_target)

    from nexgen_core.cli.skill_edit_cmds import register_edit

    register_edit(ssub)

    q = ssub.add_parser("find", description=t("Search for a skill by name or description"))
    q.add_argument("terms", nargs="+", help=t("One or more terms, ANDed together"))
    q.set_defaults(func=lambda a: _forward(["find", *a.terms]))

    q = ssub.add_parser("show", description=t("Show a skill's body"))
    q.add_argument("name")
    q.set_defaults(func=lambda a: _forward(["show", a.name]))

    q = ssub.add_parser("path", description=t("Print a skill's file path"))
    q.add_argument("name")
    q.set_defaults(func=lambda a: _forward(["path", a.name]))

    q = ssub.add_parser("sync", aliases=["apply"], description=t("Materialize the declared skills"))
    q.add_argument("--migrate-legacy", action="store_true", help=t("Quarantine the inherited views"))
    q.set_defaults(func=lambda a: _forward(["apply"] + (["--migrate-legacy"] if a.migrate_legacy else [])))

    q = ssub.add_parser("adopt", description=t("Follow the engine for the skills it ships, instead of keeping frozen copies in the Vault"))
    q.add_argument("names", nargs="*", help=t("Skills to adopt (default: list them)"))
    q.add_argument("--all", action="store_true", help=t("Every copy identical to the engine's"))
    q.add_argument("--force", action="store_true", help=t("Also adopt a copy that differs (it is kept in a backup folder)"))
    q.add_argument("--dry-run", action="store_true", help=t("Show what would change, change nothing"))
    q.set_defaults(func=lambda a: __import__("nexgen_core.skill_adopt", fromlist=["main"]).main(
        a.names, all_=a.all, force=a.force, dry_run=a.dry_run))

    q = ssub.add_parser("validate", description=t("Check the manifest without writing anything"))
    q.set_defaults(func=lambda a: _forward(["validate"]))

    q = ssub.add_parser("index", description=t("Regenerate the skill catalog"))
    q.set_defaults(func=lambda a: _forward(["index"]))

    # Third-party updates: `update`, and the older `bump` kept as a hidden alias of it.
    from nexgen_core.cli.update_cmds import register_update

    register_update(ssub, "skill")

    p.set_defaults(func=lambda a: _usage(p))


def _usage(parser) -> int:
    parser.print_help()
    return 0


def cmd_skill_list(args) -> int:
    if not getattr(args, "json", False):
        return _forward(["list"])
    from nexgen_core.cli import machine_out
    from nexgen_core.config import ConfigError
    from nexgen_core.skill_manifest import list_payload

    try:
        payload = list_payload()
    except (ConfigError, OSError) as exc:
        machine_out.emit(machine_out.failure(
            str(exc),
            t("Run 'nexgen doctor' to see what is wrong with the skills manifest, then run 'nexgen skills list' again."),
        ))
        return 1
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def cmd_skill_target(args) -> int:
    from nexgen_core.skill_targets import set_skill_target

    code, message, payload = set_skill_target(
        args.name, args.cli, args.state == "on", dry_run=getattr(args, "dry_run", False),
    )
    return switch.settle(
        args, code, message, payload, apply_change.align_skills,
        what=t("the skills of every assistant"),
        error_remedy=t("See the skill names with 'nexgen skills list', then run the command again."),
    )


def _forward(argv: list[str]) -> int:
    from nexgen_core.skills import main as skills_main

    return skills_main(argv)
