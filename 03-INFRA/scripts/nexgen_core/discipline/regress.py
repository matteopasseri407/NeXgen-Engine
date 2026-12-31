"""Per-commit proof of tested work.

Critical code never ships without a test in the same commit, and a commit titled `fix...:` that changes code must
show its tests failing on the parent's code and passing on its own, so a test that passes by construction (or
never runs) is caught. With pytest, a run counts only when it concluded (see `pytest_report`): a process closed
from outside also exits non-zero, so it is run once more and then refused. The title is the trigger for the proof; the critical-code rule applies whatever the title
says. A change that only touches comments, docstrings or blank lines changes no behaviour, so it is not a code
change here and asks for no test. A proof that came out green is remembered (see `memory`), so the same two
trees are not run again at the next push. Commits are judged a few at a time (`NEXGEN_GATE_JOBS`, 2 by default,
so several agents pushing at once do not swamp the machine), and each one reports a line as it is settled.
The rules that need no test run are judged for every commit first (`plan`), so the caller can leave the proofs
(`prove`) unstarted when something quick is already red.
A pytest proof run starts only once it has one of the computer's seats for heavy runs (`heavy_slots`): the
wait has its own limit, and running out of it is reported as a busy computer, never as a failing test.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from ..files import atomic_write_text
from . import memory, pytest_report
from .config import Config
from .essence import differs_in_code
from .gitutil import git, show, unpublished
from .violations import CODE_EXT, SHELL_EXT, TEST_PATH, Violation

from nexgen_core import heavy_slots
from nexgen_core.processes import no_window_kwargs

FIX = re.compile(r"^fix(\([^)]*\))?!?:", re.IGNORECASE)
NO_TEST = re.compile(r'nexgen:\s*no-test\s+reason="[^"]{10,}"')
TIMEOUT = 600
#: How long a proof run may wait for a seat, before and apart from its TIMEOUT.
SLOT_WAIT = heavy_slots.MAX_WAIT_SECONDS
JOBS = 2
#: git edits the repository's list of worktrees on add and remove: one at a time.
WORKTREES = threading.Lock()
NO_TESTS_RAN = 5  # pytest: everything collected was skipped or deselected
#: Environment keys that point git at the outer repository. A proof runs another
#: revision's tests: when this tool is started by a git hook (a push from a
#: linked worktree exports GIT_DIR), test code running `git -C <tmp> config`
#: would edit the real repository instead of its own scratch copy.
GIT_CONTEXT_KEYS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX",
)


def is_critical(cfg: Config, path: str, old_path: str | None = None) -> bool:
    """A declared production path, by its new name or its old one (a moved file stays covered)."""
    return (any(fnmatch(name, g) for name in (path, old_path) if name for g in cfg.review_paths)
            and not any(fnmatch(path, g) for g in cfg.review_exempt))


def _child_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if key not in GIT_CONTEXT_KEYS} | {
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _touched(root: Path, commit: str) -> list[tuple[str, str | None]]:
    """(path, previous path if moved) for every file the commit added, changed or moved."""
    out = git(root, "diff-tree", "-r", "-M", "--name-status", "--diff-filter=AMR", f"{commit}^", commit)
    rows = [line.split("\t") for line in out.splitlines()]
    return [(r[-1], r[1] if r[0][0] == "R" else None) for r in rows if len(r) > 1]


def _run(root: Path, rev: str, tests: list[str], command: str, new_tests_from: str) -> subprocess.CompletedProcess:
    argv = shlex.split(command, posix=os.name != "nt")
    if argv[0] in ("python", "python3"):
        argv[0] = sys.executable
    if pytest_report.is_pytest(argv):
        argv += pytest_report.PLAIN
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / f"t{Path(tmp).name[-8:]}"  # git names its record after this folder: keep it unique
        with WORKTREES:
            git(root, "worktree", "add", "--detach", str(tree), rev)
        try:
            for test in tests:  # the commit's tests, whichever code they run against
                (tree / test).parent.mkdir(parents=True, exist_ok=True)
                atomic_write_text(tree / test, git(root, "show", f"{new_tests_from}:{test}"))
            return _in_a_seat([*argv, *tests], tree, new_tests_from)
        finally:
            with WORKTREES:
                git(root, "worktree", "remove", "--force", str(tree), check=False)


def _in_a_seat(argv: list[str], tree: Path, commit: str) -> subprocess.CompletedProcess:
    """Run the tests holding a seat if they are pytest's; the TIMEOUT starts once the seat is held.

    The seat is marked in the child's environment only: two commits are judged in this one
    process, and each of its runs needs a seat of its own.
    """
    env, seat = _child_env(), None
    if pytest_report.is_pytest(argv):
        seat = heavy_slots.take_slot(heavy_slots.slot_dir(), lambda line: _say(f"{commit[:8]} {line}"), env,
                                     max_wait=SLOT_WAIT, required=True)
    try:
        return subprocess.run(argv, cwd=tree, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=TIMEOUT, env=env, stdin=subprocess.DEVNULL, **no_window_kwargs())
    finally:  # a run that dies or is killed for its TIMEOUT gives the seat back too
        heavy_slots.release_slot(seat, env)


def _tail(done: subprocess.CompletedProcess) -> str:
    return " | ".join((done.stdout + done.stderr).strip().splitlines()[-3:])


def _run_to_the_end(root: Path, rev: str, tests: list[str], command: str, commit: str) -> subprocess.CompletedProcess:
    """One run of the commit's tests on `rev`, repeated once when pytest did not conclude."""
    done = _run(root, rev, tests, command, commit)
    if not pytest_report.is_pytest(command.split()) or pytest_report.concluded(done):
        return done
    _say(f"{commit[:8]} not concluded (exit {done.returncode}, no pytest summary): running it once more")
    return _run(root, rev, tests, command, commit)


def _closed(done: subprocess.CompletedProcess, side: str) -> str:
    return (f"its test run {side} the fix did not conclude, twice: pytest ended without its summary, so the process "
            f"was closed from outside or never ran, and nothing was proved (exit {done.returncode}: {_tail(done)})")


def _verdict(after: subprocess.CompletedProcess, before: subprocess.CompletedProcess, pytest_run: bool) -> str | None:
    """What two finished runs show: None when the tests failed before the change."""
    if before.returncode == 0:
        return "its tests also pass on the code before the fix, so they prove nothing about the bug. Write a test that fails without the fix"
    if pytest_run and not pytest_report.concluded(before):
        return _closed(before, "before")
    if pytest_run and not pytest_report.failed(before):
        return f"nothing failed on the code before the fix (exit {before.returncode}: {_tail(before)}), so nothing was proved"
    return None


def _proof_problem(root: Path, commit: str, tests: list[str], command: str) -> str | None:
    """None when the tests fail before the change and pass after it; otherwise why that was not shown."""
    key = memory.proof_key(root, commit, tests, command)
    if key and memory.remembers(key):
        _say(f"{commit[:8]} already proven green on these trees: not run again")
        return None
    _say(f"{commit[:8]} running its tests, after and before the fix: {' '.join(Path(t).name for t in tests)}")
    pytest_run = pytest_report.is_pytest(command.split())
    try:
        after = _run_to_the_end(root, commit, tests, command, commit)
        if after.returncode == NO_TESTS_RAN:
            return "its tests were all skipped here (a missing optional dependency?), so nothing was proved"
        if after.returncode and pytest_run and not pytest_report.concluded(after):
            return _closed(after, "after")
        if after.returncode:
            return f"its tests do not pass after the fix, or the runner is missing (exit {after.returncode}: {_tail(after)})"
        before = _run_to_the_end(root, f"{commit}^", tests, command, commit)
    except heavy_slots.SlotsBusy as busy:
        return (f"this computer was busy, this is not a test result: {busy}, so its tests were not run; push again "
                f"when it is quieter ({heavy_slots.SLOTS_VAR}=0 skips the wait)")
    except (OSError, subprocess.TimeoutExpired) as err:
        return f"could not run `{command}` ({err})"
    problem = _verdict(after, before, pytest_run)
    # Remembered only when both runs said it in pytest's own words; another runner is asked every time.
    if not problem and key and pytest_run and pytest_report.concluded(after) and pytest_report.failed(before):
        memory.remember(key)
    return problem


def _differs_in_code(root: Path, commit: str, paths: list[str]) -> set[str]:
    """The subset of `paths` whose code really changed: not a comment, a docstring or a blank line.

    A path that did not exist in the parent revision (a new file, a move) counts as changed.
    """
    return {path for path in paths
            if differs_in_code(show(root, f"{commit}^:{path}"), show(root, f"{commit}:{path}"))}


def _label(root: Path, commit: str) -> str:
    return f"commit {commit[:8]} ({git(root, 'show', '-s', '--format=%s', commit).strip()[:50]})"


def _by_the_rules(root: Path, cfg: Config, commit: str) -> Violation | list[str]:
    """What needs no test run: why this commit is refused, or the tests still to prove (none: nothing to run)."""
    escape = 'or write `nexgen: no-test reason="..."` in the commit message if no test is possible'
    message = git(root, "show", "-s", "--format=%B", commit)
    if NO_TEST.search(message):
        return []
    subject = message.split("\n", 1)[0]
    touched = _touched(root, commit)
    tests = [p for p, _ in touched if TEST_PATH.search(p) and p.lower().endswith(CODE_EXT)]
    code = [p for p, _ in touched if p.lower().endswith(CODE_EXT + SHELL_EXT) and not TEST_PATH.search(p)]
    critical = [p for p, old in touched if p in code and is_critical(cfg, p, old)]
    is_fix_title = bool(FIX.match(subject))
    # A comment, a docstring or a blank line changes nothing a test could prove.
    written = _differs_in_code(root, commit, code if is_fix_title else critical)
    code = [p for p in code if p in written]
    critical = [p for p in critical if p in written]
    is_fix = is_fix_title and bool(code)  # a fix to tests, docs or config has no code to prove
    if (is_fix or critical) and not tests:
        what = "a fix needs a test that fails before it and passes after" if is_fix else "critical code changed without a test in the same commit"
        return Violation(_label(root, commit), f"{what}; add it, {escape}", "regress")
    return [t for t in tests if t.endswith(".py")] if is_fix and cfg.test_command else []


def _jobs() -> int:
    value = os.environ.get("NEXGEN_GATE_JOBS", "").strip()
    return max(1, int(value)) if value.isdecimal() else JOBS


def _say(line: str) -> None:
    """Progress goes to stderr: the verdict on stdout stays what it was."""
    print(f"gate: {line}", file=sys.stderr, flush=True)


@dataclass(frozen=True)
class Plan:
    """The commits of a push after the rules that need no test run."""

    commits: list[str]
    refused: dict[str, Violation]
    proofs: dict[str, list[str]]  # commit -> the tests that must fail before it and pass after


def plan(root: Path, cfg: Config, base: str, head: str) -> Plan:
    commits = [c for c in unpublished(root, base, head, "--no-merges")
               if git(root, "rev-parse", "--verify", "-q", f"{c}^", check=False).strip()]
    refused, proofs = {}, {}
    for commit in commits:
        judged = _by_the_rules(root, cfg, commit)
        if isinstance(judged, Violation):
            refused[commit] = judged
        elif judged:
            proofs[commit] = judged
    return Plan(commits, refused, proofs)


def _settle(root: Path, cfg: Config, planned: Plan, commit: str) -> Violation | None:
    """Why this one commit is refused, running its proof if it has one."""
    if commit in planned.proofs and (problem := _proof_problem(root, commit, planned.proofs[commit], cfg.test_command)):
        return Violation(_label(root, commit), problem, "regress")
    return planned.refused.get(commit)


def prove(root: Path, cfg: Config, planned: Plan) -> list[Violation]:
    """Run the proofs; every refusal of the plan, in commit order."""
    commits = planned.commits
    if not commits:
        return []
    total, jobs, started = len(commits), _jobs(), time.monotonic()
    _say(f"judging {total} commit(s), up to {jobs} at a time")
    found: dict[str, Violation | None] = {}
    pool = ThreadPoolExecutor(max_workers=jobs)
    try:
        running = {pool.submit(_settle, root, cfg, planned, commit): commit for commit in commits}
        for done in as_completed(running):
            commit = running[done]
            found[commit] = done.result()
            subject = git(root, "show", "-s", "--format=%s", commit).strip()[:50]
            _say(f"{len(found)}/{total} {commit[:8]} {'REFUSED' if found[commit] else 'ok'} ({subject}); "
                 f"{total - len(found)} left, {time.monotonic() - started:.0f}s so far")
    finally:  # an interrupted or broken run starts nothing more
        pool.shutdown(wait=True, cancel_futures=True)
    return [violation for commit in commits if (violation := found[commit])]


def check_commits(root: Path, cfg: Config, base: str, head: str) -> list[Violation]:
    return prove(root, cfg, plan(root, cfg, base, head))
