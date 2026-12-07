"""`update --show NAME`: what would change for one third-party item, read before anyone approves it.

One job: for one item, say the versions, the guardian's reasons, the files and lines a skill's update
touches and the text of the change, so a person (or a bot reporting to one) reads it before `--approve`.
It asks upstream the same way `--check` does, writes nothing, and cuts a long diff instead of printing
all of it. A package has no file list to show here: it says so and points at its changelog.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.marks import safe_text
from nexgen_core.thirdparty_approve import approval_problem
from nexgen_core.thirdparty_names import short_name
from nexgen_core.thirdparty_update import _VERB, _kind, inspect_upstream, machine_for

#: A diff longer than this is cut: the files and line counts above it still say how big it is.
MAX_DIFF_LINES = 400


def _git_details(target: dict, pinned: str, head: str) -> tuple[list[dict], str]:
    """(files with their line counts, the text of the change) between the pin and upstream, inside the skill."""
    from nexgen_core.thirdparty_guard import _clone_no_checkout, _normalized_scope, _run_git, _scope_pathspec

    work = Path(tempfile.mkdtemp(prefix=".nexgen-show-"))
    try:
        if not _clone_no_checkout(str(target.get("repo")), work / "clone"):
            raise RuntimeError(t("Could not download the source to read the change."))
        clone = work / "clone"
        scope = _scope_pathspec(_normalized_scope(str(target.get("scope") or ".")))
        stat = _run_git(["diff", "--numstat", "--no-renames", f"{pinned}..{head}", *scope], cwd=clone)
        files = []
        for line in stat.stdout.splitlines():
            added, removed, path = line.split("\t", 2)
            files.append({"path": path, "added": int(added) if added.isdigit() else 0,
                          "removed": int(removed) if removed.isdigit() else 0})
        body = _run_git(["diff", "--no-color", "--no-renames", f"{pinned}..{head}", *scope], cwd=clone)
        return files, body.stdout
    finally:
        shutil.rmtree(work, ignore_errors=True)


def show(*, scope: str, name: str, home: Path | None = None, vault_data: Path | None = None,
         state_dir: Path | None = None, watch=None) -> dict:
    """What changes for one item. Raises ValueError for a name that is not waiting on this machine."""
    machine = machine_for(home, vault_data, state_dir)
    with tempfile.TemporaryDirectory(prefix="nexgen-tp-show-") as scratch:
        payload, _findings = inspect_upstream(machine.home, machine.vault, Path(scratch), watch=watch)
    for tier in ("auto", "batch", "hold"):
        for item in payload.get(tier) or []:
            if isinstance(item, dict) and _kind(item) == scope and short_name(item.get("what")) == name:
                return _describe(scope, name, tier, item)
    raise ValueError(t("Nothing is waiting for '{name}': it is up to date, or no third-party item has that name.", name=name))


def _describe(scope: str, name: str, tier: str, item: dict) -> dict:
    target = item.get("target") if isinstance(item.get("target"), dict) else {}
    problem = approval_problem(item) if tier == "hold" else None
    info = {"ok": True, "name": name, "kind": scope, "tier": tier, "from": item.get("pinned"),
            "to": item.get("upstream"), "reason": item.get("plain") or "", "reasons": item.get("reasons") or [],
            "approvable": problem is None, "files": [], "lines_added": 0, "lines_removed": 0, "diff": None,
            "truncated": False, "notes": []}
    info["command"] = (f"nexgen {_VERB[scope]} update --approve {name}" if tier == "hold" and problem is None
                       else f"nexgen {_VERB[scope]} update {name}" if tier != "hold" else "")
    if problem:
        info["notes"].append(problem)
    if target.get("kind") == "git-commit":
        files, body = _git_details(target, str(item.get("pinned")), str(item.get("upstream")))
        lines = body.splitlines()
        info.update(files=files, lines_added=sum(f["added"] for f in files),
                    lines_removed=sum(f["removed"] for f in files), truncated=len(lines) > MAX_DIFF_LINES,
                    diff="\n".join(lines[:MAX_DIFF_LINES]))
    else:
        info["notes"].insert(0, t("A package has no file list here: read its changelog before approving."))
    return info


def render(info: dict) -> str:
    """The same facts as lines a person reads; the diff is printed as it is, after the files."""
    lines = [f"{info['name']} ({info['kind']}): {info['from']} -> {info['to']}  [{info['tier']}]"]
    if info["reason"]:
        lines.append(info["reason"])
    lines += [f"  {r}" for r in info["reasons"]]
    if info["files"]:
        lines.append(t("{count} files, +{added} -{removed} lines:", count=len(info["files"]),
                       added=info["lines_added"], removed=info["lines_removed"]))
        lines += [f"  {f['path']}  +{f['added']} -{f['removed']}" for f in info["files"]]
    lines += info["notes"]
    if info["diff"]:
        lines += ["", info["diff"]]
        if info["truncated"]:
            lines.append(t("(cut after {count} lines)", count=MAX_DIFF_LINES))
    if info["command"]:
        lines += ["", t("To apply it: {command}", command=info["command"])]
    return safe_text("\n".join(lines))
