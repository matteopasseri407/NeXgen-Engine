"""Git side of the vault: the clean-tree check, the commit of a written note, the git runner.

The commit's author and trailer come from the request's client (`commit_identity`),
so every write in the history names the machine and the agent that made it.
"""

from __future__ import annotations

import os
import subprocess
from typing import Any

from .note_text import _hash_text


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


    def _ensure_git_clean(self) -> None:
        # -z: NUL-separated and unquoted, so a path with spaces or accents is one entry.
        status = self._run_git_raw(["status", "--porcelain", "-z"])
        if status.returncode != 0:
            raise RuntimeError(status.stderr.strip() or "git status failed")
        entries = [entry for entry in status.stdout.split("\0") if entry]
        if any(not self._is_orphan_temp(entry) for entry in entries):
            raise RuntimeError(
                "Vault Git working tree has uncommitted changes. Nothing was written: wait for the "
                "other writer to commit, or ask the operator to commit the vault, then retry."
            )


    def _commit_note(self, rel_path: str, message: str, *, action: str) -> dict[str, Any]:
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

        _, trailers = self._policy.commit_identity(self._settings.git_author_name)
        self._run_git(["commit", "-m", safe_message, "-m", trailers, "--", rel_path], check=True)
        commit = self._run_git(["rev-parse", "HEAD"], check=True)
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
        )
