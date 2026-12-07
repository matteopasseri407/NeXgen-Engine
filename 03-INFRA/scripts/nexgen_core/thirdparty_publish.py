"""Hands a third-party update to the other machines, through the publication the Vault already has.

One job: after a pin moved and its commit was made, publish exactly the two manifests (the targeted route
of `vault push`, which commits only named files and never rebases or stashes anyone else's work), so the
other machines receive the same pin at their next alignment. A failure never undoes the update: it is
said in the summary with how to finish by hand. One setting switches it off.
"""
from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path

from nexgen_core import secret_shapes
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, skills_manifest

PUBLISH_ENV = "NEXGEN_THIRDPARTY_PUBLISH"
_OFF = {"0", "false", "no", "off"}
#: What a person types to finish a publication that did not happen.
REMEDY = "nexgen vault push"


def publishing_enabled(environ: Mapping[str, str] | None = None) -> bool:
    return (os.environ if environ is None else environ).get(PUBLISH_ENV, "").strip().lower() not in _OFF


def _has_remote(vault: Path, remote: str) -> bool:
    """True when the Vault is a repository that names this remote: without one, publishing has nowhere to go."""
    from nexgen_core.git_ops import run_git

    listed = run_git(vault, "remote")
    return listed.returncode == 0 and remote in listed.stdout.split()


def _unsafe_to_publish(vault: Path, remote: str, files: list[Path]) -> str:
    """Why publishing now would send out more than this update, or "" when it would send only the manifests.

    The publication pushes the whole branch, so it runs only when the local branch is ahead of the remote
    by commits that touch nothing but the two manifests, and the remote has nothing the branch lacks.
    """
    from nexgen_core.git_ops import run_git

    top = run_git(vault, "rev-parse", "--show-toplevel")
    branch = run_git(vault, "rev-parse", "--abbrev-ref", "HEAD")
    if top.returncode != 0 or branch.returncode != 0 or branch.stdout.strip() in ("", "HEAD"):
        return t("the Vault is not on a branch")
    root, name = Path(top.stdout.strip()).resolve(), branch.stdout.strip()
    ours = {f.resolve().relative_to(root).as_posix() for f in files}
    if run_git(vault, "fetch", remote, name, timeout=120).returncode != 0:
        return t("the remote could not be read")
    theirs = f"{remote}/{name}"
    behind = run_git(vault, "rev-list", "--count", f"HEAD..{theirs}")
    ahead = run_git(vault, "rev-list", "--reverse", f"{theirs}..HEAD")
    if behind.returncode != 0 or ahead.returncode != 0:
        return t("the remote branch could not be compared")
    if behind.stdout.strip() != "0":
        return t("the remote has commits this machine does not have yet")
    for sha in ahead.stdout.split():
        changed = run_git(vault, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha)
        if changed.returncode != 0 or not set(changed.stdout.split()) <= ours:
            return t("this Vault has other commits not published yet")
    return ""


def publish_manifests(vault: Path, files: list[Path], message: str) -> tuple[bool, str]:
    """(published, why not): the real publication of these files from this Vault."""
    from nexgen_core.git_ops import resolve_remotes
    from nexgen_core.publisher import Publisher

    remote, _mirrors = resolve_remotes(vault)
    if remote in ("local", "none") or not _has_remote(vault, remote):
        return False, t("This Vault has no remote, so there is nothing to publish to.")
    unsafe = _unsafe_to_publish(vault, remote, files)
    if unsafe:
        return False, unsafe
    code, text = Publisher(vault).publish(message=message, files=[str(f) for f in files])
    first_line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return code == 0, secret_shapes.redact(first_line)


def publish_updates(vault: Path, names: list[str], publish: Callable[[Path, list[Path], str], tuple[bool, str]] | None = None
                    ) -> tuple[bool, str]:
    """(published, note): the note is empty on success and carries the remedy otherwise."""
    if not publishing_enabled():
        return False, t("Publishing to the other machines is switched off ({setting}=0): run '{remedy}' when you want them to have it.",
                        setting=PUBLISH_ENV, remedy=REMEDY)
    files = [path for path in (skills_manifest(vault), mcp_manifest(vault)) if path.is_file()]
    message = "chore(pins): third-party update " + ", ".join(sorted(names))[:100]
    try:
        published, why = (publish or publish_manifests)(vault, files, message)
    except Exception as exc:  # noqa: BLE001 - a publication that cannot run is said in the summary, never raised
        published, why = False, f"{type(exc).__name__}: {exc}"
    if published:
        return True, ""
    return False, t("Not published to the other machines ({why}). The update is valid on this machine; finish with '{remedy}'.",
                    why=why.rstrip(".") or t("it did not go through"), remedy=REMEDY)
