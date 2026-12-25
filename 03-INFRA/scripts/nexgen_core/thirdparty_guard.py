# nexgen: one-job reason="judge one pinned third-party move: promote, batch or hold"
"""Deterministic third-party update guardian for NeXgen Engine v2.

depwatch reports WHAT moved upstream; this module judges whether the move
is boring enough to fast-forward without a human reading it. No models in
the loop, ever: every rule below is static, auditable, and wrong in the
safe direction (a suspicious update is held, never waved through).

Three verdicts, in order of trust:

- AUTO: provably zero behavior change (the vendored bytes are identical
  between pin and HEAD). Nothing the runtimes load can differ.
- BATCH: safe-shaped and small (prose/docs only, descendant commit,
  patch-only npm). Shown as a one-shot list for a single human yes.
- HOLD: everything else (new scripts, hooks, non-prose files touched,
  rewritten history, minor/major npm jumps). Per-item manual review.

NEVER notifies, NEVER writes pins or manifests: v1 only writes the
machine-readable verdict file next to depwatch's report, for
`nexgen info` and a future batch-apply command to read. Being offline
is not an incident: git/npm failures hold the item, they never fail
the run.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.files import atomic_write_text
from nexgen_core.depwatch import PinFinding
from nexgen_core.processes import no_window_kwargs

from nexgen_core.thirdparty_guard_scope import (  # noqa: E402,F401 - moved out; re-exported for every caller
    APPROVED_MODE,
    AUTO,
    BATCH,
    BATCH_MAX_FILES,
    BATCH_MAX_LINES,
    GITLINK_MODE,
    HOLD,
    HOOK_NAMES,
    PROSE_SUFFIXES,
    SCRIPT_SUFFIXES,
    SYMLINK_MODE,
    _added_file_violation,
    _empty_scope_verdict,
    _in_scope,
    _normalized_scope,
    _parse_name_status_z,
    _scope_pathspec,
)

GIT_TIMEOUT_SECONDS = 120

STRICT_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


@dataclass
class GuardFinding:
    what: str
    verdict: str = HOLD
    reasons: list[str] = field(default_factory=list)
    pinned: str = ""
    upstream: str = ""
    #: One line a non-technical human can say yes or no to.
    plain: str = ""


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=str(cwd),
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        timeout=GIT_TIMEOUT_SECONDS,
        **no_window_kwargs(),
    )


def _resolve_clone_target(repo: str) -> str:
    try:
        from nexgen_core.skill_sources import clone_url

        return clone_url(repo)
    except Exception:  # noqa: BLE001 - guard failure is reported, never raises
        return repo


def _clone_no_checkout(repo: str, dest: Path) -> bool:
    target = _resolve_clone_target(repo)
    res = _run_git(
        ["clone", "--quiet", "--no-checkout", "--filter=blob:none", target, str(dest)],
        cwd=dest.parent,
    )
    if res.returncode == 0:
        return True
    shutil.rmtree(dest, ignore_errors=True)
    res = _run_git(["clone", "--quiet", "--no-checkout", target, str(dest)], cwd=dest.parent)
    return res.returncode == 0


def _modes_at_head(work: Path, head: str, scope: str) -> dict[str, str] | None:
    """{path: mode} for everything the scope owns at HEAD, None if unreadable.

    One recursive listing for the whole scope: asking git per file would
    spawn a process for every file of a large skill.
    """
    listing = _run_git(["ls-tree", "-r", "-z", head, *_scope_pathspec(scope)], cwd=work)
    if listing.returncode != 0:
        return None
    modes: dict[str, str] = {}
    for record in listing.stdout.split("\0"):
        meta, _, name = record.partition("\t")
        mode = meta.split(" ", 1)[0] if meta else ""
        if name and mode:
            modes[name] = mode
    return modes


def _scope_shape_problem(
    work: Path, head: str, scope: str, scoped: list[tuple[str, str]],
) -> tuple[str, str] | None:
    """The (reason, plain) that holds this scope's shape, or None.

    A scope that is not a tree at HEAD cannot be compared, so "no diff" must
    not read as "identical bytes". Every scoped path must be a plain blob at
    HEAD: the mode is checked on all of them, not only on the new files,
    because a symlink the pin already carried can be retargeted in place.
    """
    if scope not in (".", ""):
        probe = _run_git(["cat-file", "-t", f"{head}:{scope}"], cwd=work)
        if probe.returncode != 0 or probe.stdout.strip() != "tree":
            return (f"scope {scope!r} is not a tree at HEAD",
                    t("The folder it names does not exist in this version: look at it first."))
    modes = _modes_at_head(work, head, scope)
    if modes is None:
        return ("inspection failed at ls-tree, cannot verify",
                t("I could not check it properly: it stays where it is and I will try again by myself."))
    for _, name in scoped:
        mode = modes.get(name)
        if mode is None or mode == APPROVED_MODE:
            continue  # deleted in this update, or exactly what a file should be
        if mode == SYMLINK_MODE:
            return (f"symlink in the skill: {name}",
                    t("There is a link to a file outside the skill ({name}): look at it first.", name=name))
        if mode == GITLINK_MODE:
            return (f"gitlink in the skill: {name}",
                    t("There is a reference to another repository ({name}): look at it first.", name=name))
        if mode.endswith("755"):
            return (f"executable file in the skill: {name}",
                    t("There is a file that can run by itself ({name}): look at it first.", name=name))
        return (f"unusual mode {mode!r} on {name}",
                t("A file is recorded in an unusual way ({name}): look at it first.", name=name))
    return None


def _check_skill_history(finding, work, pinned, head):
    """Check both revisions and ancestry before reading the diff."""
    for rev in (pinned, head):
        probe = _run_git(["rev-parse", "--verify", f"{rev}^{{commit}}"], cwd=work)
        if probe.returncode != 0:
            finding.reasons.append(t("rev {rev} not reachable, cannot verify", rev=rev[:9]))
            finding.plain = t("Something is off in the version numbers: look at it first.")
            return finding
    ancestor = _run_git(["merge-base", "--is-ancestor", pinned, head], cwd=work)
    if ancestor.returncode != 0:
        finding.reasons.append(t("HEAD is not a descendant of the pin: history rewritten"))
        finding.plain = t("The project's history was rewritten: unusual, look at it first.")
        return finding

    return None


def _check_skill_main_file(finding, work, head, scope, _ok):
    """Apply one ordered rule for a changed skill."""
    skill_md = "SKILL.md" if scope in (".", "") else f"{scope}/SKILL.md"
    tree = _run_git(["ls-tree", head, skill_md], cwd=work)
    if not _ok(tree, "ls-tree"):
        return finding
    if not tree.stdout.strip():
        finding.reasons.append(t("SKILL.md missing at HEAD in the vendored scope"))
        finding.plain = t("The skill's main file disappears: look at it first.")
        return finding
    return None


def _check_skill_added_files(finding, scoped):
    """Apply one ordered rule for a changed skill."""
    for name in (name for flag, name in scoped if flag == "A"):
        if violation := _added_file_violation(name):
            finding.reasons.append(violation[0])
            finding.plain = violation[1]
            return finding
    return None


def _check_skill_hooks(finding, scoped):
    """Apply one ordered rule for a changed skill."""
    touched_hooks = [
        name for _, name in scoped
        if Path(name).name in HOOK_NAMES or "/hooks/" in name
    ]
    if touched_hooks:
        finding.reasons.append(t("hook wiring touched: {value}", value=', '.join(touched_hooks[:5])))
        finding.plain = t("It touches the automatic hooks ({names}): look at it first.", names=', '.join(touched_hooks[:2]))
        return finding
    return None


def _check_skill_prose(finding, scoped):
    """Apply one ordered rule for a changed skill."""
    foreign = [name for _, name in scoped if Path(name).suffix.lower() not in PROSE_SUFFIXES]
    if foreign:
        finding.reasons.append(t("non-prose files touched: {value}", value=', '.join(foreign[:5])))
        finding.plain = t("It changes files that are not text ({names}): look at it first.", names=', '.join(foreign[:2]))
        return finding
    return None


def _check_skill_size(finding, work, pinned, head, scope_arg, _ok):
    """Apply one ordered rule for a changed skill."""
    numstat = _run_git(["diff", "--numstat", f"{pinned}..{head}", *scope_arg], cwd=work)
    if not _ok(numstat, "diff"):
        return finding
    files, lines = 0, 0
    for line in numstat.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            files += 1
            lines += int(parts[0]) + int(parts[1])
    if files > BATCH_MAX_FILES or lines > BATCH_MAX_LINES:
        finding.reasons.append(t("too big to batch blindly ({files} files, {lines} lines)",
                                 files=files, lines=lines))
        finding.plain = t("Too much changes at once ({files} files): look at it first.", files=files)
        return finding

    finding.verdict = BATCH
    finding.reasons.append(f"prose-only, {files} files, {lines} lines")
    finding.plain = t("Only text was touched up ({files} files): no new program, same author.", files=files)
    return finding


def _judge_skill_changes(finding, work, pinned, head, scope, scope_arg, scoped, _ok):
    """Apply the file rules in their original order."""
    if _check_skill_main_file(finding, work, head, scope, _ok) is not None:
        return finding
    if _check_skill_added_files(finding, scoped) is not None:
        return finding
    if _check_skill_hooks(finding, scoped) is not None:
        return finding
    if _check_skill_prose(finding, scoped) is not None:
        return finding
    return _check_skill_size(finding, work, pinned, head, scope_arg, _ok)


def judge_github_skill(
    what: str, repo: str, pinned: str, head: str, scope: str = ".",
) -> GuardFinding:
    """Verdict for one github-pinned skill, from the diff alone."""
    finding = GuardFinding(what=what, pinned=pinned, upstream=head)
    scope = _normalized_scope(scope)
    tmp_parent = Path(tempfile.gettempdir())
    held = tempfile.TemporaryDirectory(prefix=".nexgen-guard-", dir=tmp_parent, ignore_cleanup_errors=True)
    work = Path(held.name) / "clone"

    def _ok(proc: subprocess.CompletedProcess[str], step: str) -> bool:
        if proc.returncode == 0:
            return True
        finding.reasons.append(t("inspection failed at {step}, cannot verify", step=step))
        finding.plain = t("I could not check it properly: it stays where it is and I will try again by myself.")
        return False

    try:
        if not _clone_no_checkout(repo, work):
            finding.reasons.append(t("cannot clone for inspection"))
            finding.plain = t("I could not download it to check it: I will try again by myself next time.")
            return finding
        if _check_skill_history(finding, work, pinned, head) is not None:
            return finding

        scope_arg = _scope_pathspec(scope)
        # -z: NUL-separated paths, never C-quoted. A quoted non-ASCII
        # name ("skills/demo/\303\251vil.py") would otherwise miss the
        # scope check, read as an empty diff, and wrongly verdict AUTO.
        status = _run_git(["diff", "--name-status", "-z", f"{pinned}..{head}", *scope_arg], cwd=work)
        if not _ok(status, "diff"):
            return finding
        entries = _parse_name_status_z(status.stdout)
        scoped = [(flag, name) for flag, name in entries if _in_scope(name, scope)]
        if violation := _scope_shape_problem(work, head, scope, scoped):
            finding.reasons.append(violation[0])
            finding.plain = violation[1]
            return finding
        if not scoped:
            finding.verdict, reason, plain = _empty_scope_verdict(entries, scope)
            finding.reasons.append(reason)
            finding.plain = plain
            return finding

        return _judge_skill_changes(finding, work, pinned, head, scope, scope_arg, scoped, _ok)
    except (OSError, subprocess.TimeoutExpired) as exc:
        finding.reasons.append(t("inspection failed: {exc}", exc=exc))
        finding.plain = t("The check stopped halfway: it stays where it is and I will try again by myself.")
        return finding
    finally:
        held.cleanup()


def _npm_jump_rule(
    old_v: tuple[int, int, int], new_v: tuple[int, int, int],
    pinned: str, latest: str,
) -> tuple[str, str, str]:
    """Pure jump rule, no verdict objects: moved verbatim from the judge."""
    if new_v[0] != old_v[0]:
        return (HOLD, f"major jump {pinned} -> {latest}: read the changelog",
                t("A big jump ({pinned} -> {latest}): look at it calmly.", pinned=pinned, latest=latest))
    if new_v[1] != old_v[1]:
        return (HOLD, f"minor jump {pinned} -> {latest}: read the changelog",
                t("It brings new things ({pinned} -> {latest}): look at it first.", pinned=pinned, latest=latest))
    return (BATCH, f"patch jump {pinned} -> {latest}",
            t("A small touch-up ({pinned} -> {latest}), same line: no new features.", pinned=pinned, latest=latest))


def judge_npm_package(what: str, pinned: str, latest: str) -> GuardFinding:
    """Verdict for one npm pin: patch-only batches, the rest is held.

    Even a patch ships code that runs, so npm never fast-forwards alone:
    the best verdict here is a one-shot list with exact versions. Anything
    that is not a strict patch jump (minor, major, date trains) is held
    for a human to read the changelog first.
    """
    finding = GuardFinding(what=what, pinned=pinned, upstream=latest)
    old, new = STRICT_SEMVER_RE.match(pinned.strip()), STRICT_SEMVER_RE.match(latest.strip())
    if not old or not new:
        finding.reasons.append(t("not a strict x.y.z version, cannot judge the jump"))
        finding.plain = t("The version is written in an unusual way: I cannot judge it, it stays where it is.")
        return finding
    old_v = tuple(int(g) for g in old.groups())
    new_v = tuple(int(g) for g in new.groups())
    if new_v <= old_v:
        finding.reasons.append(t("upstream is not newer"))
        finding.plain = t("Nothing new: it stays where it is.")
        return finding
    verdict, reason, plain = _npm_jump_rule(old_v, new_v, pinned, latest)
    finding.verdict = verdict
    finding.reasons.append(reason)
    finding.plain = plain
    return finding


def _finding_route(finding: PinFinding) -> str:
    """Pure routing rule, no verdict objects: moved verbatim from the judge."""
    if not finding.stale or finding.upstream is None:
        return "current"
    if finding.what.startswith("module "):
        return "module"
    if finding.kind == "git-commit":
        return "git-commit"
    if finding.kind == "npm-version":
        return "npm-version"
    return "unknown"


def judge_finding(
    finding: PinFinding, skill_scopes: dict[str, str] | None = None,
) -> GuardFinding:
    """Routes one stale depwatch finding to the right deterministic judge."""
    route = _finding_route(finding)
    if route == "current":
        verdict = GuardFinding(what=finding.what, pinned=finding.pinned,
                               upstream=finding.upstream or "")
        verdict.reasons.append(t("nothing moved or unreachable"))
        verdict.plain = t("Nothing new: it stays where it is.")
        return verdict
    if route == "module":
        # A module's component is a program or a patched launcher, not a pin in a manifest: it is
        # replaced where it runs, after trying it. Even a patch jump is held, because the Playwright
        # wrapper edits that exact version's files and a "small touch-up" would stop it starting.
        verdict = GuardFinding(what=finding.what, pinned=finding.pinned, upstream=finding.upstream)
        verdict.reasons.append(t("a component of a module: replaced where it runs, after trying it, never "
                                 "rewritten from here"))
        verdict.plain = t("It is a component of a module (a program or a patched launcher): update it by hand after trying it. Here it is only reported.")
        return verdict
    if route == "git-commit":
        match = re.match(r"^skill '([^']+)'", finding.what)
        name = match.group(1) if match else ""
        scope = (skill_scopes or {}).get(name, ".")
        # The key (repo) travels in the label as "(github owner/name)".
        repo_match = re.search(r"\(github ([^)]+)\)", finding.what)
        git_match = re.search(r"\(git ([^)]+)\)", finding.what)
        key = (repo_match or git_match).group(1) if (repo_match or git_match) else ""
        if not key:
            verdict = GuardFinding(what=finding.what, pinned=finding.pinned,
                                   upstream=finding.upstream)
            verdict.reasons.append(t("cannot tell which repo to inspect"))
            verdict.plain = t("I cannot tell where it comes from: it stays where it is.")
            return verdict
        return judge_github_skill(finding.what, key, finding.pinned, finding.upstream, scope)
    if route == "npm-version":
        return judge_npm_package(finding.what, finding.pinned, finding.upstream)
    verdict = GuardFinding(what=finding.what, pinned=finding.pinned,
                           upstream=finding.upstream)
    verdict.reasons.append(t("unknown pin kind '{kind}'", kind=finding.kind))
    verdict.plain = t("Unknown type: it stays where it is.")
    return verdict


def _target_of_pin(finding: PinFinding, skill_scopes: dict[str, str] | None) -> dict | None:
    """Where the bump command must rewrite this pin, if it may.

    Only precise targets come back: a vague target is a held item, never
    a rewritten file. The target names the exact field (commit, deps.rev,
    install token, deps spec, mcp arg), because one entry can pin the
    same string twice for two different upstreams with two verdicts.
    """
    if finding.kind == "git-commit":
        match = re.match(r"^skill '([^']+)'", finding.what)
        repo_match = re.search(r"\(github ([^)]+)\)", finding.what)
        if match and repo_match:
            name = match.group(1)
            return {"kind": "git-commit", "skill": name,
                    "repo": repo_match.group(1), "field": "commit",
                    "scope": (skill_scopes or {}).get(name, ".")}
        git_match = re.search(r"\(git ([^)]+)\)", finding.what)
        if match and git_match:
            name = match.group(1)
            return {"kind": "git-commit", "skill": name,
                    "repo": git_match.group(1), "field": "deps.rev",
                    "scope": (skill_scopes or {}).get(name, ".")}
        return None
    if finding.kind == "npm-version":
        match = re.match(r"^skill '([^']+)' \(npm ([^)]+)\)", finding.what)
        if match:
            return {"kind": "npm-version", "manifest": "skills",
                    "skill": match.group(1), "package": match.group(2)}
        match = re.match(r"^MCP server '([^']+)' \(npm ([^)]+)\)", finding.what)
        if match:
            return {"kind": "npm-version", "manifest": "mcp",
                    "server": match.group(1), "package": match.group(2)}
    return None


def run_guardian(
    findings: list[PinFinding],
    state_dir: Path,
    skill_scopes: dict[str, str] | None = None,
) -> dict:
    """Judges every stale finding and writes the verdict file. Read-only
    apart from that file: never touches manifests, pins, or the network
    beyond bounded git inspection clones. Never raises, never notifies."""
    verdicts: list[GuardFinding] = []
    targets: list[dict | None] = []
    try:
        stale = [f for f in findings if f.stale and f.upstream is not None]
        for item in stale:
            try:
                verdicts.append(judge_finding(item, skill_scopes))
            except Exception as exc:  # noqa: BLE001 - guard failure is reported, never raises
                held = GuardFinding(what=item.what, pinned=item.pinned,
                                    upstream=item.upstream or "")
                held.reasons.append(t("judge crashed: {exc}", exc=exc))
                held.plain = t("The check broke: it stays where it is.")
                verdicts.append(held)
            targets.append(_target_of_pin(item, skill_scopes))

        def _item(v: GuardFinding, target: dict | None) -> dict:
            return {"what": v.what, "pinned": v.pinned, "upstream": v.upstream,
                    "reasons": v.reasons, "plain": v.plain, "target": target}

        payload = {
            "checked_at": time.time(),
            "auto": [_item(v, t) for v, t in zip(verdicts, targets) if v.verdict == AUTO],
            "batch": [_item(v, t) for v, t in zip(verdicts, targets) if v.verdict == BATCH],
            "hold": [_item(v, t) for v, t in zip(verdicts, targets) if v.verdict == HOLD],
        }
        sidecar = Path(state_dir) / "nexgen" / "third-party-guard.json"
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(sidecar, json.dumps(payload, indent=2) + "\n")
        return {"ok": True, "auto": len(payload["auto"]),
                "batch": len(payload["batch"]), "hold": len(payload["hold"])}
    except Exception as exc:  # noqa: BLE001 - guard failure is reported, never raises
        return {"ok": False, "error": str(exc)}
