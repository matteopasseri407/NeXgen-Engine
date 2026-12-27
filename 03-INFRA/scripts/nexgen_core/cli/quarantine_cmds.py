"""`nexgen vault quarantine`: list, diff and delete the branches the sync set aside.

A branch is deleted only with `--delete <branch>` and `--yes` together: its commits may exist nowhere else.
`--dry-run` names those commits and changes nothing.
"""
from __future__ import annotations

import sys

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def register(vsub) -> None:
    q = vsub.add_parser("quarantine", description=t("Inspect or clean up quarantine branches"))
    q.add_argument("--diff", metavar="BRANCH", help=t("Show diff against main for a quarantine branch"))
    q.add_argument("--delete", metavar="BRANCH", help=t("Delete a reconciled quarantine branch"))
    q.add_argument("--yes", action="store_true", help=t("Confirm the deletion"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_quarantine)


def _say(args, code: int, text: str, *, remedy: str = "", **fields) -> int:
    """One result: the JSON object, or the sentence (on stderr when it is a refusal that needs a next step)."""
    if getattr(args, "json", False):
        payload = {"changed": False, "dry_run": bool(getattr(args, "dry_run", False)), **fields}
        return machine_out.finish(code, payload, error=text, remedy=remedy)
    print(text, file=sys.stderr if code == 2 else sys.stdout)
    if code == 2 and remedy:
        print(remedy, file=sys.stderr)
    return code


def cmd_quarantine(args) -> int:
    from nexgen_core.paths import resolve_vault_data

    vault = resolve_vault_data()
    if getattr(args, "delete", None):
        return _delete(args, vault, args.delete)
    if getattr(args, "diff", None):
        return _diff(args, vault, args.diff)
    return _list(args, vault)


def _see_list() -> str:
    return t("List the branches with 'nexgen vault quarantine', then run the command again.")


def _delete(args, vault, branch: str) -> int:
    from nexgen_core.git_ops import list_quarantine_branches, run_git

    if not branch.startswith("quarantine/"):
        return _say(args, 1, t("Refusing to delete '{branch}': only quarantine/* branches can be deleted with this command.", branch=branch), remedy=_see_list())
    if branch not in list_quarantine_branches(vault):
        return _say(args, 1, t("There is no quarantine branch named '{branch}'.", branch=branch), remedy=_see_list())
    commits = run_git(vault, "log", "--oneline", f"main..{branch}").stdout.splitlines()
    if getattr(args, "dry_run", False):
        text = "\n".join([t("Would delete {branch}, with {count} commit(s) that are not on main. Nothing was changed.",
                            branch=branch, count=len(commits)), *commits])
        return _say(args, 0, text, branch=branch, commits=commits)
    if not getattr(args, "yes", False):
        return _say(args, 2, t("Not deleted: removing a branch needs an explicit confirmation."),
                    remedy=t("Look first with --dry-run, then repeat the command with --yes."),
                    branch=branch, commits=commits)
    result = run_git(vault, "branch", "-D", branch)
    if result.returncode != 0:
        return _say(args, 1, t("Error deleting branch {branch}: {error}", branch=branch, error=result.stderr.strip()), remedy=_see_list())
    return _say(args, 0, t("Deleted quarantine branch {branch}", branch=branch), changed=True, branch=branch, commits=commits)


def _diff(args, vault, branch: str) -> int:
    from nexgen_core.git_ops import run_git

    result = run_git(vault, "diff", f"main..{branch}")
    if result.returncode == 0:
        return _say(args, 0, result.stdout, branch=branch, diff=result.stdout)
    return _say(args, 1, t("Error getting diff for {branch}: {error}", branch=branch, error=result.stderr.strip()), remedy=_see_list())


def _list(args, vault) -> int:
    from nexgen_core.git_ops import list_quarantine_branches

    branches = list_quarantine_branches(vault)
    if getattr(args, "json", False):
        return _say(args, 0, "", branches=branches)
    if not branches:
        print(t("No quarantine branches in the Vault."))
        return 0
    print(t("Quarantine branches ({count}):", count=len(branches)))
    for branch in branches:
        print(f"  - {branch}")
    print(t("\nTo view diff: nexgen vault quarantine --diff <branch>"))
    print(t("To delete after reconciliation: nexgen vault quarantine --delete <branch> --yes"))
    return 0
