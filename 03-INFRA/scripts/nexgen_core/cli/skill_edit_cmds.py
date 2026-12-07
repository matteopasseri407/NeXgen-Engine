"""`nexgen skill add` and `nexgen skill remove`: the parsers and the answers, nothing else.

The work is in `skill_add`; the alignment and the one-JSON-object answer are `switch.settle`, the same as
`skill target` and `mcp add`. No prompt anywhere: a bot and a person at a terminal run the same command.
"""
from __future__ import annotations

from nexgen_core import apply_change
from nexgen_core.cli import switch
from nexgen_core.config import SKILL_TARGETS
from nexgen_core.i18n import t


def register_edit(ssub) -> None:
    q = ssub.add_parser("add", help=t("Add a skill to the skills manifest (a Vault skill or a pinned GitHub one)"))
    q.add_argument("name", help=t("Name of the skill"))
    q.add_argument("--source", required=True, metavar="SOURCE",
                   help=t("'vault' for a skill in your Vault, or a GitHub repository (owner/name)"))
    q.add_argument("--cli", action="append", dest="clis", choices=sorted(SKILL_TARGETS), metavar="CLI",
                   help=t("Only for this CLI (repeatable; default: every CLI)"))
    q.add_argument("--path", help=t("Folder of the skill inside the repository (default: the root)"))
    q.add_argument("--approve", action="store_true",
                   help=t("A person read it and says yes to a skill the guardian held for approval"))
    _common(q)
    q.set_defaults(func=cmd_skill_add)

    q = ssub.add_parser("remove", help=t("Remove a skill from the skills manifest, with a backup"))
    q.add_argument("name", help=t("Name of the skill"))
    _common(q)
    q.set_defaults(func=cmd_skill_remove)


def _common(parser) -> None:
    parser.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    parser.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    switch.add_no_sync(parser)


def cmd_skill_add(args) -> int:
    from nexgen_core.skill_add import add_skill

    code, message, payload = add_skill(
        args.name, args.source, clis=args.clis, path=args.path, approve=args.approve,
        dry_run=getattr(args, "dry_run", False),
    )
    return switch.settle(
        args, code, message, payload, apply_change.align_skills,
        what=t("the skills of every assistant"),
        error_remedy=t("Check the name and the source, then run the command again (see 'nexgen skills add --help')."),
    )


def cmd_skill_remove(args) -> int:
    from nexgen_core.skill_add import remove_skill

    code, message, payload = remove_skill(args.name, dry_run=getattr(args, "dry_run", False))
    return switch.settle(
        args, code, message, payload, apply_change.align_skills,
        what=t("the skills of every assistant"),
        error_remedy=t("See the skill names with 'nexgen skills list', then run the command again."),
    )
