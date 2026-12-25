"""Moves the engine's folder from one version to another without touching what the person has in it.

One job: the folder itself. It says which of a person's files a move would write over, moves the files with a git
command that refuses to overwrite, puts back a move that was cut half way, and, for the way back, keeps a changed
file aside and returns it. Nothing here ever resets the folder by force: only bytes proven to be the engine's own
are replaced. Each function takes the `updater` module's view first, so a test that replaces `updater._git` still does.
"""
from __future__ import annotations

import filecmp
import json
import os
import shutil
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from nexgen_core import updater_lock, updater_rescue
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t

#: Where files of the person wait while the engine goes back under them, and the list of what is there.
KEPT_FOLDER = "update-kept"
KEPT_LIST = "files.json"


def names(git: Callable, repo: Path, *args: str) -> list[str]:
    """The paths one git command prints, NUL separated: spaces, accents and quotes arrive as they are."""
    return [name for name in git(repo, *args).stdout.split("\0") if name]


def holds(git: Callable, repo: Path, commit: str, path: str) -> bool:
    return git(repo, "cat-file", "-e", f"{commit}:{path}", check=False).returncode == 0


def is_ancestor(git: Callable, repo: Path, older: str, newer: str) -> bool:
    return git(repo, "merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def in_the_way(git: Callable, repo: Path, to: str) -> list[str]:
    """The person's files a move to `to` would write over: changed and not saved, or new where `to` brings a file.

    A file that is missing from the folder is not in the way: the move puts it there. Ignored files count too.
    """
    moved = names(git, repo, "diff", "--name-status", "--no-renames", "-z", "HEAD", to)
    changed = set(names(git, repo, "diff", "--name-only", "--no-renames", "-z", "HEAD"))
    rows = list(zip(moved[::2], moved[1::2]))
    # A name that only changes its capital letters is one file on Windows and macOS, and it is the engine's.
    leaving = {path.casefold() for status, path in rows if status == "D"}
    return [
        path for status, path in rows if os.path.lexists(repo / path)
        and (path.casefold() not in leaving if status == "A" else path in changed)
    ]


def move(u, repo: Path, state_dir: Path, command: Iterable[str], to: str):
    """Runs the git command that moves the folder to `to`, again a few times while a program holds a file open.

    An agent CLI, an MCP server started from this tree or the antivirus lets go within seconds. A try that failed is
    put back first, so a retry never meets a half-moved folder. The journal says where the move was going.
    """
    origin = u._git(repo, "rev-parse", "HEAD").stdout.strip()
    updater_lock.note(state_dir, moving_from=origin, moving_to=to)
    updater_rescue.leave(state_dir)  # from here to the end of the move the engine may be made of two versions
    moved = u._git(repo, *command, check=False)
    for wait in u.MERGE_RETRY_SECONDS:
        if moved.returncode == 0 or not u._file_in_use(moved):
            break
        put_half_move_back(u, repo, origin, to)
        print(t("A program is holding a file of the engine open; trying again in {seconds}s...", seconds=f"{wait:g}"), flush=True)
        time.sleep(wait)
        moved = u._git(repo, *command, check=False)
    if moved.returncode == 0:
        updater_rescue.forget(state_dir)
    return moved


def _finished(u, repo: Path, origin: str, to: str) -> bool:
    """Whether the move from `origin` to `to` got to its last act, which is moving the branch."""
    if is_ancestor(u._git, repo, origin, to):
        return is_ancestor(u._git, repo, to, "HEAD")
    return not is_ancestor(u._git, repo, origin, "HEAD")


def settle(u, repo: Path, state_dir: Path) -> None:
    """Puts the folder in order after a move that was cut off or refused, and returns the files kept aside."""
    if u._git(repo, "rev-parse", "--quiet", "--verify", "MERGE_HEAD", check=False).returncode == 0:
        u._git(repo, "merge", "--quit")  # forgets the merge and leaves every file: an abort could take one away
    journal = updater_lock.read_journal(state_dir)
    origin = str(journal.get("moving_from") or journal.get("previous_head") or "")
    to = str(journal.get("moving_to") or journal.get("target_rev") or "")
    # Where the spare program is still there the run died in the move itself: a file may be cut short after the branch moved.
    if origin and to and (updater_rescue.script(state_dir).exists() or not _finished(u, repo, origin, to)):
        put_half_move_back(u, repo, origin, to)
    updater_rescue.forget(state_dir)
    put_kept_back(u, repo, state_dir)


def put_half_move_back(u, repo: Path, origin: str, to: str) -> None:
    """Undoes a move from `origin` to `to` that stopped half way: the folder shows the saved version (HEAD) again.

    Only a file the move itself wrote, or took away, goes back. One with any other content was changed by the person
    since, and stays exactly as it is.
    """
    moved = names(u._git, repo, "diff", "--name-only", "--no-renames", "-z", origin, to)
    arriving = set(names(u._git, repo, "ls-tree", "-r", "--name-only", "-z", to))
    saved = set(names(u._git, repo, "ls-tree", "-r", "--name-only", "-z", "HEAD"))
    u._git(repo, "read-tree", to)
    unlike_new = set(names(u._git, repo, "diff", "--name-only", "--no-renames", "-z"))
    u._git(repo, "read-tree", "HEAD")
    unlike_saved = set(names(u._git, repo, "diff", "--name-only", "--no-renames", "-z"))
    for path in moved:
        if path in saved and path not in unlike_saved:
            continue
        there = os.path.lexists(repo / path)
        if there and not (path in arriving and (path not in unlike_new or _cut_short(u, repo, to, path))):
            continue
        if path in saved:
            u._git(repo, "--literal-pathspecs", "checkout", "-q", "HEAD", "--", path)
        elif there:
            (repo / path).unlink()


def _cut_short(u, repo: Path, to: str, path: str) -> bool:
    """Whether the file is only the beginning of the arriving one: git was killed while it wrote it."""
    try:
        written = (repo / path).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
    except OSError:  # nexgen: allow reason="a file that cannot be read cannot be called the engine's: it stays"
        return False
    whole = u._git(repo, "cat-file", "blob", f"{to}:{path}").stdout.replace("\r\n", "\n")
    return whole.startswith(written.rstrip("\r\ufffd"))


def keep_aside(u, repo: Path, state_dir: Path, paths: list[str]) -> None:
    """Copies the person's files out of the folder, then lets the saved version take their place there."""
    if not paths:
        return
    folder = state_dir / KEPT_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    kept = {}
    for number, path in enumerate(paths):
        shutil.copy2(repo / path, folder / str(number), follow_symlinks=False)
        kept[str(number)] = path
    atomic_write_text(folder / KEPT_LIST, json.dumps(kept, ensure_ascii=False))  # last: the list vouches for the copies
    for path in paths:
        if holds(u._git, repo, "HEAD", path):
            u._git(repo, "--literal-pathspecs", "checkout", "-q", "HEAD", "--", path)
        else:
            u._git(repo, "--literal-pathspecs", "rm", "-q", "--cached", "--ignore-unmatch", "--", path)
            (repo / path).unlink()


def put_kept_back(u, repo: Path, state_dir: Path) -> None:
    """Returns the files `keep_aside` took, byte by byte. One written again since keeps its new content, the copy goes beside it."""
    folder = state_dir / KEPT_FOLDER
    if not (folder / KEPT_LIST).is_file():
        return
    kept = json.loads((folder / KEPT_LIST).read_text(encoding="utf-8"))
    rewritten = set(names(u._git, repo, "diff", "--name-only", "--no-renames", "-z", "HEAD"))
    for number, path in kept.items():
        if not os.path.lexists(folder / number):
            continue  # returned by a run that was cut off right after
        home = repo / path
        if home.is_file() and filecmp.cmp(home, folder / number, shallow=False):
            continue  # it never left, or it is already back
        if os.path.lexists(home) and (path in rewritten or not holds(u._git, repo, "HEAD", path)):
            home = home.with_name(f"{home.stem} ({t('kept by the update')}){home.suffix}")
        home.parent.mkdir(parents=True, exist_ok=True)
        arriving = home.with_name(f".{home.name}.nexgen")
        shutil.copy2(folder / number, arriving, follow_symlinks=False)
        os.replace(arriving, home)
        (folder / number).unlink()
    shutil.rmtree(folder, ignore_errors=True)
