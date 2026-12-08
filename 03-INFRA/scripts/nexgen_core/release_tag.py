"""The tag step of `release ship`: sign the tag, prove installed copies accept it, push it.

One job: put the signed `vX.Y.Z` tag on origin, or stop having pushed nothing.
`ShipStop` lives here so that this step and `release_ship.py`, which re-exports
it, raise the same exception without importing each other.
"""
from __future__ import annotations

import sys

from nexgen_core.release_checks import required_annotation


class ShipStop(Exception):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"{step}: {reason}")
        self.step = step
        self.reason = reason


class TagStep:
    """The tag methods of `Shipper`, which provides `run`, `repo`, `engine_root` and the plumbing they call."""

    def _published_tag(self, tag: str) -> bool:
        """True when origin already has this tag: a rerun reuses the release, it does not remake it."""
        return bool(self._do("git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}").strip())

    def _local_tag(self, tag: str) -> str | None:
        """The commit this machine's own tag points at, or None when there is no such tag."""
        found = self.run(["git", "rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{commit}}"], self.repo)
        return found.stdout.strip() if found.returncode == 0 and found.stdout.strip() else None

    def _tag(self, version: str, sha: str) -> str:
        tag = f"v{version}"
        self._enter(f"tag {tag}")
        if self._published_tag(tag):
            self.log(f"   {tag} is already on origin: reusing the published tag")
            return tag
        # A tag this machine made but never pushed (an interrupted run) is reused, not
        # remade: `git tag -s` would refuse an existing name and the release would stop
        # one step from the end.
        local = self._local_tag(tag)
        if local is not None and local != sha:
            raise ShipStop(self._step, f"the local {tag} points at {local[:8]}, not at {sha[:8]}: "
                                       f"delete it by hand (git tag -d {tag}) and run ship again")
        created = local is None
        if created:
            # The checks this release was verified against travel in the annotation:
            # release.yml reads the same rule with its own token, which cannot read
            # main's branch protection.
            self._do("git", "tag", "-s", tag, "-m", f"Release {tag}",
                     *required_annotation(self._required_checks()), sha, what="signing the tag")
        trust = self.engine_root / "scripts" / "nexgen_core" / "release_trust.py"
        verdict = self.run(
            [sys.executable, str(trust), tag, "--repo", str(self.repo),
             "--trust-dir", str(self.engine_root / "agent-universal-layer" / "trust")],
            self.repo,
        )
        if verdict.returncode != 0:
            line = (verdict.stdout or verdict.stderr).strip().splitlines()
            if created:
                self.run(["git", "tag", "-d", tag], self.repo)
            cleanup = "tag deleted, nothing pushed" if created else f"{tag} left as it was, nothing pushed"
            raise ShipStop(self._step, f"installed copies would refuse it ({line[-1] if line else 'no verdict'}); {cleanup}")
        self._do("git", "push", "-q", "origin", tag)
        return tag
