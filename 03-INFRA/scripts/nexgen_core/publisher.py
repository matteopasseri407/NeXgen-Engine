#!/usr/bin/env python3
"""The publisher (vault-push): safe publication of changes for NeXgen Engine v2.

Contract:
1. Acquires the host-wide exclusive lock (shared with the Guard).
2. Runs commit and push as a single atomic operation.
3. If the remote has moved ahead, attempts a clean rebase; on conflict it stops without destroying data.
4. Syncs the configured mirrors on a best-effort basis.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.git_ops import (  # noqa: E402 - sys.path shim for cloned checkout
    get_current_branch,
    publish_changes,
    resolve_remotes,
)
from nexgen_core.git_ops_state import pending_changes  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.lock import LockTimeoutError, host_mutation  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.paths import resolve_engine_root, resolve_vault_data  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault_readonly import readonly_reason  # noqa: E402 - sys.path shim for cloned checkout


def _resolve_branch(vault_data: Path) -> str:
    # Same precedence as the checks: whoever forces the branch via
    # the environment variable also forces it for publishing.
    return (
        os.environ.get("KNOWLEDGE_VAULT_BRANCH")
        or get_current_branch(vault_data)
    )


class Publisher:
    """Publication manager for vault-push."""

    def __init__(self, vault_data: Path | None = None) -> None:
        _v = resolve_vault_data(override=vault_data)
        self.vault_data = _v

    def publish(
        self,
        message: str = "update: vault sync",
        files: list[str] | None = None,
        timeout: float = 30.0
    ) -> tuple[int, str]:
        """Runs the full publication flow under lock. A busy lock is its own exit code: a caller waits and retries."""
        try:
            return self._publish_locked(message=message, files=files, timeout=timeout)
        except LockTimeoutError as exc:
            return exc.exit_code, str(exc)

    def _publish_locked(
        self,
        message: str = "update: vault sync",
        files: list[str] | None = None,
        timeout: float = 30.0
    ) -> tuple[int, str]:
        with host_mutation("vault-push", timeout=timeout):
            reason = readonly_reason(self.vault_data, engine_root=resolve_engine_root())
            if reason:
                # The clone a gateway reads is not the copy notes are written
                # to: a push from here is what left a server with unpublished
                # commits and a history nobody could fast-forward.
                return 1, t(
                    "Refusing to publish from this vault clone ({reason}). Notes are written with the vault-library.",
                    reason=reason,
                )
            auth_remote, mirrors = resolve_remotes(self.vault_data)
            if not get_current_branch(self.vault_data):
                # A detached HEAD commits onto a commit no branch points at, and
                # the push then compares the wrong branch. Refuse before committing.
                return 1, "HEAD is detached: check out a branch before publishing"
            branch = _resolve_branch(self.vault_data)

            success, msg = publish_changes(
                repo_dir=self.vault_data,
                branch=branch,
                remote=auth_remote,
                mirrors=mirrors,
                commit_msg=message,
                files_to_commit=files,
            )

            if not success:
                return 1, msg
            left = [] if files else sorted(pending_changes(self.vault_data))
            if left:
                return 1, msg + "\n" + t(
                    "Not published, still waiting here: {files}. Publish each one by name: nexgen vault push <file>",
                    files=", ".join(left),
                )
            return 0, msg


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vault-push",
        description=t("Publishes the Vault's commits to the authoritative remote"),
    )
    parser.add_argument("-m", "--message", default="update: vault sync", help=t("Commit message"))
    parser.add_argument("files", nargs="*", help=t("Specific files to publish"))
    return parser


def _run_publish(args: argparse.Namespace) -> int:
    pub = Publisher()
    code, msg = pub.publish(message=args.message, files=args.files or None)
    print(msg)
    return code


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the vault-push (v2) command."""
    args = _build_parser().parse_args(argv)
    return _run_publish(args)


if __name__ == "__main__":
    sys.exit(main())
