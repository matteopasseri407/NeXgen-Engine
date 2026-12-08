"""Git side of the vault: the clean-tree check, the commit of a written note, the git runner.

The commit's author and trailer come from the request's client (`commit_identity`),
so every write in the history names the machine and the agent that made it.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
from typing import Any, Iterator

from .note_text import _hash_text

#: How many changed files a refused write names before it only counts them.
_NAMED_CHANGES = 10


class GitMixin:
    """Git commands and commits of `VaultService`."""

    @staticmethod
    def _is_orphan_temp(entry: str) -> bool:
        """An untracked `.<note>.<random>.tmp`: what `_write_note_file` leaves if the process dies
        between creating its temporary file and renaming it. It is never committed, so it showed up
        as an uncommitted change and every later write was refused until someone removed it by hand."""
        if not entry.startswith("?? "):
            return False
        name = entry[3:].rsplit("/", 1)[-1]
        return name.startswith(".") and name.endswith(".tmp")


    def _ensure_git_clean(self) -> str:
        """Refuse a dirty tree, and answer the commit it was found clean on ("" before the first one).

        The commit is read first: a push that lands after it makes the tree look dirty here, or makes the
        branch move refuse in `_commit_staged`.
        """
        base = self._run_git_raw(["rev-parse", "--verify", "--quiet", "HEAD"]).stdout.strip()
        # -z: NUL-separated and unquoted, so a path with spaces or accents is one entry.
        status = self._run_git_raw(["status", "--porcelain", "-z", "--untracked-files=all"])
        if status.returncode != 0:
            raise RuntimeError(status.stderr.strip() or "git status failed")
        changed: list[str] = []
        entries = iter(entry for entry in status.stdout.split("\0") if entry)
        for entry in entries:
            if self._is_orphan_temp(entry):
                continue
            changed.append(entry[3:])
            if "R" in entry[:2] or "C" in entry[:2]:
                changed.append(next(entries, ""))  # a rename or copy carries its old path as one more entry
        if changed:
            raise RuntimeError(self._uncommitted_refusal(changed))
        return base


    def _uncommitted_refusal(self, changed: list[str]) -> str:
        """Which files block the write and what to do. A file this caller may not read is never named."""
        named = sorted({path for path in changed if self._path_allowed(path) and self._policy.can_read(path)})
        listed = ", ".join(named[:_NAMED_CHANGES])
        if len(named) > _NAMED_CHANGES:
            listed += f" and {len(named) - _NAMED_CHANGES} more"
        if len(named) < len(set(changed)):
            listed += "; some files are not shown to this computer" if listed else "files not shown to this computer"
        return (
            f"Vault Git working tree has uncommitted changes in: {listed}. Nothing was written. If another "
            "writer is at work, retry in a minute. If it stays, the person at the server looks with "
            "'git --git-dir=<repository> --work-tree=<vault folder> status', then commits those files to keep "
            "them or restores them to drop them; then retry."
        )


    def _commit_note(self, rel_path: str, message: str, *, action: str, base: str) -> dict[str, Any]:
        safe_message = self._normalize_commit_message(message)
        self._run_git(["add", "--", rel_path], check=True)

        diff = self._run_git_raw(["diff", "--cached", "--quiet", "--", rel_path])
        if diff.returncode == 0:
            self._cached_index = None
            current_commit = self._run_git(["rev-parse", "HEAD"], check=True)
            current_text = (self.root / rel_path).read_text(encoding="utf-8")
            return {
                "path": rel_path,
                "action": action,
                "committed": False,
                "commit": current_commit,
                "content_hash": _hash_text(current_text),
                "message": safe_message,
            }
        if diff.returncode != 1:
            raise RuntimeError(diff.stderr.strip() or "git diff --cached failed")

        commit = self._commit_staged(rel_path, safe_message, base)
        current_text = (self.root / rel_path).read_text(encoding="utf-8")
        self._cached_index = None
        return {
            "path": rel_path,
            "action": action,
            "committed": True,
            "commit": commit,
            "content_hash": _hash_text(current_text),
            "message": safe_message,
        }


    def _commit_staged(self, rel_path: str, message: str, base: str) -> str:
        """Commit the index and move the branch from `base` to it, only if it is still at `base`.

        `git commit` would stack the write on whatever the branch holds now, silently undoing a push that
        landed since the note was read. The expected old value makes that a refusal.
        """
        _, trailers = self._policy.commit_identity(self._settings.git_author_name)
        tree = self._run_git(["write-tree"], check=True)
        parents = ["-p", base] if base else []
        commit = self._run_git(["commit-tree", tree, *parents, "-m", message, "-m", trailers], check=True)
        moved = self._run_git_raw(["update-ref", "-m", f"commit: {message}", "HEAD", commit, base])
        if moved.returncode != 0:
            raise RuntimeError(
                "The vault changed while this note was being written. Nothing was written: "
                "call read_note and retry."
            )
        return commit


    @contextlib.contextmanager
    def _undone_on_failure(self, rel_path: str, base: str) -> Iterator[None]:
        """Around one write and its commit: if either fails, the path goes back and git's error goes up.

        Left written or staged, that one path would refuse every later write of every client.
        """
        target = self.root / rel_path
        before = target.read_bytes() if target.exists() else None
        try:
            yield
        except Exception:
            self._abandon_write(rel_path, before, base)
            raise


    def _abandon_write(self, rel_path: str, before: bytes | None, base: str) -> None:
        """Put the one path this write touched back: to `before`, or to the branch if a push moved it."""
        head = self._run_git_raw(["rev-parse", "--verify", "--quiet", "HEAD"]).stdout.strip()
        if head:
            self._run_git_raw(["reset", "-q", "HEAD", "--", rel_path])
        else:
            self._run_git_raw(["rm", "-q", "-f", "--cached", "--ignore-unmatch", "--", rel_path])
        self._cached_index = None
        target = self.root / rel_path
        if head != base:
            if self._run_git_raw(["checkout", "-q", "HEAD", "--", rel_path]).returncode != 0:
                target.unlink(missing_ok=True)
        elif before is None:
            target.unlink(missing_ok=True)
        elif not target.exists() or target.read_bytes() != before:
            target.write_bytes(before)


    def _normalize_commit_message(self, message: str) -> str:
        cleaned = " ".join(message.strip().split())
        if not cleaned:
            cleaned = "vault: update note"
        return cleaned[:200]


    def _run_git(self, args: list[str], *, check: bool) -> str:
        result = self._run_git_raw(args)
        if check and result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
        return result.stdout.strip()


    def _run_git_raw(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        if self._settings.git_dir is None:
            raise RuntimeError("VAULT_GIT_DIR is not configured")

        env = os.environ.copy()
        env["HOME"] = env.get("HOME") or "/tmp"
        author, _ = self._policy.commit_identity(self._settings.git_author_name)
        env["GIT_AUTHOR_NAME"] = author
        env["GIT_AUTHOR_EMAIL"] = self._settings.git_author_email
        env["GIT_COMMITTER_NAME"] = author
        env["GIT_COMMITTER_EMAIL"] = self._settings.git_author_email

        command = [
            "git",
            f"--work-tree={self.root}",
            f"--git-dir={self._settings.git_dir}",
            *args,
        ]
        return subprocess.run(
            command,
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            env=env,
            timeout=30,
            # Never the server's own input: on Windows a git that inherits a pipe being read hangs.
            stdin=subprocess.DEVNULL,
            # A server started without a console on Windows would open a window for every git it runs.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
