"""The guardian's verdict on a skill nobody has vetted yet: the same rules as an update, on every file.

One job: for a skill about to be switched on for the first time there is no earlier pin to compare with, so the
whole skill is read as if every file had just been added and the update rules run on it unchanged: a new script,
hook wiring, a link or an executable file holds it; prose and a small size let it through. The guardian's own
steps are called, not copied, so a new rule there reaches `skill add` the day it exists. Nothing in the
skill is executed: git lists and diffs bytes, that is all.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core import thirdparty_guard as guard

#: Git's empty tree: the "before" of a skill that did not exist.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _reasons_for(finding: guard.GuardFinding, step: str) -> guard.GuardFinding:
    finding.reasons.append(t("inspection failed at {step}, cannot verify", step=step))
    finding.plain = t("I could not check it properly: it stays where it is.")
    return finding


def _files_in_scope(work: Path, head: str, scope: str) -> list[str] | None:
    listing = guard._run_git(["ls-tree", "-r", "-z", "--name-only", head, *guard._scope_pathspec(scope)], cwd=work)
    if listing.returncode != 0:
        return None
    return [name for name in listing.stdout.split("\0") if name]


def _judge_files(finding, work: Path, head: str, scope: str) -> guard.GuardFinding:
    names = _files_in_scope(work, head, scope)
    if names is None:
        return _reasons_for(finding, "ls-tree")
    scoped = [("A", name) for name in names]
    if violation := guard._scope_shape_problem(work, head, scope, scoped):
        finding.reasons.append(violation[0])
        finding.plain = violation[1]
        return finding

    def _ok(proc: subprocess.CompletedProcess[str], step: str) -> bool:
        if proc.returncode != 0:
            _reasons_for(finding, step)
        return proc.returncode == 0

    return guard._judge_skill_changes(
        finding, work, EMPTY_TREE, head, scope, guard._scope_pathspec(scope), scoped, _ok,
    )


def judge_new_skill(what: str, repo: str, head: str, scope: str = ".") -> guard.GuardFinding:
    """The verdict (`batch` or `hold`) for this skill at this commit; a failure to look is a hold."""
    finding = guard.GuardFinding(what=what, pinned="", upstream=head)
    scope = guard._normalized_scope(scope)
    held = tempfile.TemporaryDirectory(prefix=".nexgen-skill-add-", ignore_cleanup_errors=True)
    work = Path(held.name) / "clone"
    try:
        if not guard._clone_no_checkout(repo, work):
            finding.reasons.append(t("cannot clone for inspection"))
            finding.plain = t("I could not download it to check it: try again when you are online.")
            return finding
        probe = guard._run_git(["rev-parse", "--verify", f"{head}^{{commit}}"], cwd=work)
        if probe.returncode != 0:
            return _reasons_for(finding, "rev-parse")
        return _judge_files(finding, work, head, scope)
    except (OSError, subprocess.TimeoutExpired) as exc:
        finding.reasons.append(t("inspection failed: {exc}", exc=exc))
        finding.plain = t("The check stopped halfway: it stays where it is.")
        return finding
    finally:
        held.cleanup()
