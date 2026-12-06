"""The two git probes the dependency watch makes against a remote, and nothing else.

``depwatch`` watches pins, and two of its kinds ask a repository what it holds now: a
pinned commit asks for HEAD, a rolling release asks for its highest plain tag. Both are
the same shape (one ``git ls-remote``, one short timeout, "unreachable right now" as
None), so the spawn is written once, here, instead of twice inside a module that had
already grown past its one job. Both probes run windowless: the periodic beat has no
console of its own, so a console child of it would flash a window that steals focus on
every call, unattended and unwatched.
"""
from __future__ import annotations

import logging
import re
import subprocess

from nexgen_core.processes import no_window_kwargs

logger = logging.getLogger(__name__)

#: Long enough for a cold DNS and TLS handshake on a slow line, short enough that a beat ends.
GIT_LS_REMOTE_TIMEOUT_SECONDS = 8

#: A release tag this watch understands (``v1.2.3`` or ``1.2.3``); anything else is not a version.
STRICT_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def _ls_remote(args: list[str]) -> subprocess.CompletedProcess[str] | None:
    """One windowless ``git ls-remote``, or None when git itself could not run.

    The only place this module starts a process: the timeout, the no-window flags and
    the "a probe that cannot answer is not an incident" rule are written once for both
    probes, so one of them cannot drift from the other.
    """
    try:
        return subprocess.run(
            ["git", "ls-remote", *args],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, timeout=GIT_LS_REMOTE_TIMEOUT_SECONDS, **no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.debug("git ls-remote did not answer (%s)", type(exc).__name__)
        return None


def _target(repo: str) -> str:
    """The URL to ask, for the way a manifest writes a repository.

    A manifest names a GitHub skill the way people write it (``owner/name``); that
    shorthand is resolved to a clone URL first, mirroring what the materializer clones,
    otherwise every shorthand skill lands in "could not be checked" forever.
    """
    try:
        from nexgen_core.skill_sources import clone_url

        return clone_url(repo)
    except Exception as exc:  # noqa: BLE001 - clone_url is total; defensive fallback keeps the check offline-safe
        logger.debug("clone_url failed (%s)", type(exc).__name__)
        return repo


def remote_head(repo: str) -> str | None:
    """The remote HEAD commit of ``repo``, or None if it is unreachable right now."""
    result = _ls_remote([_target(repo), "HEAD"])
    if result is None or result.returncode != 0 or not result.stdout.strip():
        return None
    return result.stdout.split()[0].strip()


def latest_tag(repo: str) -> str | None:
    """The highest plain ``X.Y.Z`` tag of ``repo``, or None if it is unreachable right now."""
    result = _ls_remote(["--tags", "--refs", _target(repo)])
    if result is None or result.returncode != 0:
        return None
    best: tuple[int, int, int] | None = None
    for line in result.stdout.splitlines():
        match = STRICT_TAG_RE.match(line.rpartition("refs/tags/")[2].strip())
        if match:
            version = tuple(int(g) for g in match.groups())
            best = version if best is None or version > best else best
    return ".".join(str(n) for n in best) if best else None
