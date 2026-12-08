"""Register the planning and first-run verbs alongside the alignment command."""
from __future__ import annotations

from nexgen_core.i18n import t
from nexgen_core.cli.machine_out import add_write_options
from nexgen_core.memory import choice as memory_choice


def register_plan_and_init(sub, cmd_plan, cmd_init) -> None:
    """Keep the planning and installer options together in their original order."""
    p = sub.add_parser("plan", help=t("Show what an apply would change, without changing anything"))
    p.add_argument("--check", action="store_true", help=t("Exit non-zero when drift is found"))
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
    memory_choice.add_options(p)
    p.set_defaults(func=cmd_init)


def register_runtime(sub, cmd_runtime) -> None:
    """Register the runtime checks and its writing repair action."""
    p = sub.add_parser("runtime", help=t("The engine's own Python environment (libraries the lane needs)"))
    runtime_sub = p.add_subparsers(dest="runtime_action", required=True)
    check = runtime_sub.add_parser("check", help=t("Exit non-zero when an essential library cannot be imported"))
    check.add_argument("--json", action="store_true", help=t("Machine-readable output"))
    ensure = runtime_sub.add_parser("ensure", help=t("Create or repair the environment from the engine's dependency list"))
    add_write_options(ensure)
    p.set_defaults(func=cmd_runtime)
