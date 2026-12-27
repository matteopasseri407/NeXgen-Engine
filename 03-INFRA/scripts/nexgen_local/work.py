"""`nexgen local work`: the local model does a list of jobs, one at a time, and only proven work is committed.

One job: the round. For each job: the instruction and who uses its words go to the model's bot; the files it
touched are compared with the allowed paths; the job's own commands judge them; green is committed, red goes
back to the model; out of attempts, the folder is put back. It works only on a clean git folder on a branch
that is not the main one, and never pushes. `work_list` reads the list, `work_bot` talks, `work_guard` stops.
"""
from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from nexgen_core.i18n import t
from nexgen_core.processes import force_stop_process_tree, no_window_kwargs, windows_command_argv

from . import work_guard
from .work_list import Job, WorkError

MAIN_BRANCHES = {"main", "master", "trunk"}
#: The word a model writes to give a job up; asked for in every language.
GIVE_UP = "CANNOT DO"
OUTPUT_CHARS = 1800
FINISHED = ("done", "failed", "declined")


def _git(space: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args], cwd=space, capture_output=True, encoding="utf-8",
        errors="replace", stdin=subprocess.DEVNULL, timeout=600, check=False,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LITERAL_PATHSPECS": "1"}, **no_window_kwargs())
    if check and done.returncode != 0:
        raise WorkError("git_failed", t("git {verb} failed: {error}", verb=args[0], error=done.stderr.strip()[:300]))
    return done


def _head(space: Path) -> str:
    branch = _git(space, "symbolic-ref", "-q", "HEAD", check=False).stdout.strip()
    return f"{_git(space, 'rev-parse', 'HEAD').stdout.strip()} {branch}"


def changed(space: Path) -> dict[str, str]:
    """Path -> git status, for everything that differs from HEAD (ignored files are not seen)."""
    listed = _git(space, "status", "--porcelain", "-z", "-uall", "--no-renames").stdout
    return {row[3:]: row[:2] for row in listed.split("\0") if row}


def check_space(space: Path) -> Path:
    """The folder a run may write in: the root of a clean git folder, on a branch that is not the main one."""
    space = space.resolve()
    top = _git(space, "rev-parse", "--show-toplevel", check=False) if space.is_dir() else None
    if not top or top.returncode != 0 or Path(top.stdout.strip()).resolve() != space:
        raise WorkError("not_a_space", t("{path} is not the root of a git folder", path=space))
    branch = _git(space, "symbolic-ref", "--short", "HEAD", check=False).stdout.strip()
    default = _git(space, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False).stdout.strip()
    if not branch or branch in MAIN_BRANCHES | {default.partition("/")[2]}:
        raise WorkError("main_branch", t("The work needs a branch of its own, not the main one or a detached head"))
    if changed(space):
        raise WorkError("dirty_space", t("{path} has changes not yet committed: nothing was started", path=space))
    return space


def restore(space: Path, keep: tuple[str, ...] = ()) -> None:
    """Put back what differs from HEAD, except `keep`; new files are removed one by one, by name."""
    for path in changed(space):
        if path in keep:
            continue
        if _git(space, "cat-file", "-e", f"HEAD:{path}", check=False).returncode == 0:
            _git(space, "checkout", "-q", "HEAD", "--", path)
            continue
        _git(space, "rm", "-q", "--cached", "--force", "--ignore-unmatch", "--", path)
        target = space / path
        if target.is_dir() and not target.is_symlink():
            raise WorkError("cannot_restore", t("{path} is a new folder of its own: remove it by hand", path=target))
        target.unlink(missing_ok=True)


def _allowed(path: str, job: Job) -> bool:
    """`*` crosses folders; a path ending in `/` means all that is under it."""
    return any(fnmatch.fnmatchcase(path, rule) or rule.endswith("/") and path.startswith(rule) for rule in job.paths)


def _violations(space: Path, job: Job) -> list[str]:
    """What the model touched and may not have."""
    said = []
    for path, state in changed(space).items():
        target = space / path
        new = state in ("??", "A ", "AM")
        if new and target.is_file() and not target.read_bytes().strip():
            if not _allowed(path, job):
                _git(space, "rm", "-q", "--cached", "--force", "--ignore-unmatch", "--", path)
                target.unlink()  # a model without a terminal empties a file to remove it
                continue
        if not _allowed(path, job):
            said.append(t("{path}: you may not change it", path=path))
        elif target.is_symlink():
            said.append(t("{path}: links are not allowed", path=path))
        elif not new and target.is_file() and not target.read_bytes().strip():
            said.append(t("{path}: it is now empty", path=path))
    return said


def _excerpt(output: str) -> str:
    """The part of a failing command worth sending back: from the first error mark, else both ends."""
    text = output.strip()
    marks = [text.find(mark) for mark in ("FAILED", "failing tests", "error TS", "Error", "error:")]
    start = min((mark for mark in marks if mark >= 0), default=-1)
    if start >= 0:
        return text[start:start + OUTPUT_CHARS]
    half = OUTPUT_CHARS // 2
    return text if len(text) <= OUTPUT_CHARS else f"{text[:half]}\n…\n{text[-half:]}"


def run_check(space: Path, argv: tuple[str, ...], seconds: float) -> str | None:
    """None when the command is green, else what it said. Output goes to a file: a child cannot hold a pipe open."""
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(
                windows_command_argv([shutil.which(argv[0]) or argv[0], *argv[1:]]), cwd=space, stdout=output,
                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=os.name != "nt",
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, **no_window_kwargs())
        except OSError as exc:
            raise WorkError("check_unstartable", t("The check {command} cannot start: {error}",
                                                   command=argv[0], error=exc)) from exc
        try:
            code = process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            force_stop_process_tree(process, process_group=None if os.name == "nt" else process.pid)
        if code == 0:
            return None
        output.seek(0)
        said = _excerpt(output.read().decode("utf-8", errors="replace"))
    return t("The command took too long.\n{output}", output=said) if code is None else said


def _run_hidden(space: Path, job: Job, seconds: float) -> str | None:
    """The checks the model never sees: only that one failed goes back, never what it printed."""
    for hidden in job.hidden:
        target = space / hidden.target
        if target.exists() or target.is_symlink():
            return t("{path}: this name is reserved, remove your file", path=hidden.target)
        made = [parent for parent in target.parents if not parent.exists()]
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(hidden.source, target)
            red = run_check(space, hidden.run, seconds)
        finally:
            target.unlink(missing_ok=True)
            for folder in made:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
        if red is not None:
            return t("A further check you cannot see failed: some case of the instruction is not handled yet.")
    return None


def judge(space: Path, job: Job, seconds: float) -> tuple[tuple[str, ...], str | None]:
    """The model's files, and None when they are proven, else what to send back.

    The commands never run on a forbidden change, and what they leave behind is removed: it is not the model's.
    """
    wrong = _violations(space, job)
    files = tuple(changed(space))
    if wrong:
        return files, t("To fix:") + "\n- " + "\n- ".join(wrong)
    try:
        return files, _prove(space, job, seconds)
    finally:
        restore(space, keep=files)


def _prove(space: Path, job: Job, seconds: float) -> str | None:
    for argv in job.checks:
        red = run_check(space, argv, seconds)
        if red is not None:
            return t("Red check ({command}):\n{output}", command=" ".join(argv), output=red)
    return _run_hidden(space, job, seconds)


def users_of(space: Path, words: tuple[str, ...]) -> str:
    """Where the words appear: files and lines, without the text. A model left alone misses some."""
    if not words:
        return ""
    found = _git(space, "grep", "-n", "-I", "-w", "-F", *[part for word in words for part in ("-e", word)], check=False)
    places: dict[str, list[str]] = {}
    for line in found.stdout.splitlines():
        path, _, rest = line.partition(":")
        places.setdefault(path, []).append(rest.partition(":")[0])
    listed = [f"{path}: {', '.join(lines[:8])}{'…' if len(lines) > 8 else ''}" for path, lines in places.items()]
    return "\n".join(listed[:80] + (["…"] if len(listed) > 80 else []))


def first_message(space: Path, job: Job) -> str:
    used = users_of(space, job.words)
    parts = [job.instruction, t("Work only in this folder: {path}", path=space.as_posix()),
             t("You may change only: {paths}", paths=", ".join(job.paths)),
             t("Make the changes with your tools. You have no terminal: the checks are run for you. If the job "
               "cannot be done well, change nothing and write {word} and why.", word=GIVE_UP)]
    if used:
        parts.append(t("Who uses {words} (file: lines). Look at all of them before saying it is done:\n{places}",
                       words=", ".join(job.words), places=used))
    return "\n\n".join(parts)


def commit(space: Path, job: Job, files: tuple[str, ...], model: str) -> tuple[str, str | None]:
    """Commit the proven files with the hooks and signing this folder has; a refusal is one more red check."""
    _git(space, "add", "-A", "--", *files)
    body = t("Written by the local model {model}, judged by the job's checks.", model=model or "?")
    done = _git(space, "commit", "-q", "-m", job.title, "-m", body, check=False)
    if done.returncode != 0:
        return "", t("The commit was refused:\n{output}", output=_excerpt(done.stdout + done.stderr))
    return _git(space, "rev-parse", "--short", "HEAD").stdout.strip(), None


def do_job(space: Path, job: Job, ask: Callable, stop: Callable[[], str | None]) -> dict:
    """One job from its first message to a commit or a folder put back; the record of how it went."""
    started = time.monotonic()
    record = {"name": job.name, "title": job.title, "outcome": "failed", "attempts": 0,
              "tokens_in": 0, "tokens_out": 0, "model": "", "commit": "", "reason": ""}
    head = _head(space)
    try:
        message = first_message(space, job)
        while record["attempts"] < job.attempts:
            left = job.minutes * 60 - (time.monotonic() - started)
            why = stop()
            if why or left <= 0:
                record.update({"outcome": "stopped", "reason": why} if why else
                              {"reason": record["reason"] or t("the minutes of the job ran out")})
                break
            record["attempts"] += 1
            reply = ask(message, left)
            for key, count in (("tokens_in", reply.tokens_in), ("tokens_out", reply.tokens_out)):
                record[key] = None if count is None or record[key] is None else record[key] + count
            record["model"] = reply.model or record["model"]
            if _head(space) != head:
                raise WorkError("head_moved", t("The branch or its last commit changed during the turn: look at it"))
            if not changed(space):
                record["reason"] = reply.text[:1200] or t("no file changed")
                if GIVE_UP in reply.text.upper():
                    record["outcome"] = "declined"
                    break
                message = t("No file changed. Make the changes with your tools, or write {word} and why.", word=GIVE_UP)
                continue
            files, red = judge(space, job, max(left, 60))
            if _head(space) != head:
                raise WorkError("head_moved", t("A check committed or changed branch: look at the folder"))
            if red is None:
                record["commit"], red = commit(space, job, files, record["model"])
            if red is None:
                head = _head(space)
                record.update(outcome="done", reason="")
                break
            record["reason"] = red[:1200]
            message = f"{red}\n\n" + t("Your changes are still in the files: correct those.")
    except WorkError as exc:  # no answer, a moved head, git refusing: the run ends, what was spent stays recorded
        record.update(outcome="stopped", reason=exc.message)
    finally:
        # Also after an error or Ctrl+C: nothing unproven stays. A moved head is left as found, for the person.
        if _head(space) == head:
            restore(space)
    record["seconds"] = round(time.monotonic() - started)
    return record


def finished(results: Path) -> set[str]:
    """The jobs a previous run closed: a stopped one is tried again."""
    if not results.is_file():
        return set()
    rows = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["name"] for row in rows if row.get("outcome") in FINISHED}


def run(space: Path, jobs: list[Job], results: Path, rules: work_guard.Settings,
        ask: Callable, say: Callable[[str], None]) -> list[dict]:
    """Every job not yet closed, in order, one record each in `results`; ends at the first reason to stop."""
    done = finished(results)
    records = []
    for job in jobs:
        if job.name in done:
            continue
        why = work_guard.reason_to_stop(rules)
        if why:
            say(t("Stopping: {reason}", reason=why))
            break
        say(f"▶ {job.name}")
        record = do_job(space, job, ask, lambda: work_guard.reason_to_stop(rules))
        record = {"when": datetime.now().isoformat(timespec="seconds"), **record}
        with results.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        records.append(record)
        say(t("  {outcome}, attempts {attempts}, {seconds} s {commit}", outcome=record["outcome"],
              attempts=record["attempts"], seconds=record["seconds"], commit=record["commit"]))
        if record["outcome"] == "stopped":
            say(t("Stopping: {reason}", reason=record["reason"]))
            break
    return records
