#!/usr/bin/env python3
"""One command from `developer` to a published, signed release.

One job: run the release traphila in order, from the bump to the push, and stop
at the first step that is not green. The machine half of it (`--install`) lives
in `release_install.py`, where the steps are pinned by the same tests.

The steps were always the same and always done by hand: bump, open the
`developer -> main` pull request, wait for its checks, merge, wait for the CI
on the merge commit (the release workflow refuses a tag before that is green),
sign the tag, check that installed copies would accept it, push it, wait for
the release workflow, and wait for `sync-developer` to bring main back. Each
wait is a place where a person either stares at a terminal or forgets a step.

`ship` does them in order and stops at the first one that is not green, with
the step and the reason on one line. It signs with whatever key this
machine's git is configured to sign with (`user.signingkey`, `gpg.format`):
every maintainer machine has its own key, listed in `trust/release-signers.txt`,
and the tag is verified against the *installed* copy's list before it is
pushed, so a key that the fleet would refuse never reaches the remote.

It is safe to run again after a stop: a version that is already bumped is not
bumped twice, and an open release pull request is reused.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.paths import resolve_engine_root  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_core.release import bump_version_files, compute_next_version, is_semver, newer_version  # noqa: E402
from nexgen_core.release_checks import by_name as checks_by_name, commit_checks, pr_head_visible, pr_required_checks, required_annotation, required_checks, verdict  # noqa: E402
from nexgen_core.release_gpg import MsysGpgError, check_windows_msys_gpg as _gpg_check  # noqa: E402
from nexgen_core.release_git import answer as _answer, default_run as _default_run, push_if_ahead  # noqa: E402
from nexgen_core.release_install import Installer, InstallProblem  # noqa: E402

#: Checks that fail on purpose on this pull request and say nothing about the
#: release: the lane guard rejects pushes that do not come from a feature lane.
IGNORED_CHECKS = ("lane-guard",)

#: The name this machine's own smoke is published under: `smoke-windows` on the
#: Windows desktop (what the release flow calls it), and a name that cannot
#: shadow a CI job's check anywhere else.
SMOKE_CONTEXT = "smoke-windows" if sys.platform == "win32" else "smoke-local"


class ShipStop(Exception):
    def __init__(self, step: str, reason: str) -> None:
        super().__init__(f"{step}: {reason}")
        self.step = step
        self.reason = reason


@dataclass
class Shipper:
    repo: Path
    engine_root: Path
    run: Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]] = _default_run
    sleep: Callable[[float], None] = time.sleep
    log: Callable[[str], None] = print
    poll_seconds: float = 30.0
    wait_limit_seconds: float = 3600.0
    branch: str = "developer"
    install_log: Path | None = None
    _step: str = field(default="start", init=False)

    # -- plumbing ---------------------------------------------------------

    def _do(self, *argv: str, what: str = "") -> str:
        result = self.run(argv, self.repo)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            raise ShipStop(self._step, f"{what or ' '.join(argv[:3])} failed: {detail[-1] if detail else result.returncode}")
        return result.stdout.strip()

    def _enter(self, step: str) -> None:
        self._step = step
        self.log(f"== {step}")

    def _wait(self, probe: Callable[[], str | None], what: str) -> str:
        """Polls `probe` until it returns a value. `probe` raises to stop."""
        waited = 0.0
        while True:
            value = probe()
            if value is not None:
                return value
            if waited >= self.wait_limit_seconds:
                raise ShipStop(self._step, f"gave up waiting for {what} after {int(waited)}s")
            self.sleep(self.poll_seconds)
            waited += self.poll_seconds

    # -- steps ------------------------------------------------------------

    def _prepare(self, bump: str, notes: str) -> str:
        self._enter("prepare")
        try:
            _gpg_check(self.run, self.repo)
        except MsysGpgError as exc:
            raise ShipStop(self._step, str(exc)) from None
        current_branch = self._do("git", "rev-parse", "--abbrev-ref", "HEAD")
        if current_branch != self.branch:
            raise ShipStop(self._step, f"run it from '{self.branch}', not '{current_branch}'")
        if self._do("git", "status", "--porcelain"):
            raise ShipStop(self._step, "the working tree has uncommitted changes")
        self._do("git", "fetch", "--tags", "origin")
        self._do("git", "merge", "--ff-only", f"origin/{self.branch}", what="fast-forward to origin")

        version = (self.repo / "VERSION").read_text(encoding="utf-8").strip()
        tags = [t for t in self._do("git", "tag", "--list", "v*", "--sort=-v:refname").split() if is_semver(t[1:])]
        newest = tags[0][1:] if tags else "0.0.0"
        if newer_version(version, newest):
            self.log(f"   VERSION {version} is already ahead of v{newest}: not bumping again")
            stuck = push_if_ahead(self.run, self.repo, self.branch)
            if stuck:
                raise ShipStop(self._step, stuck)
            return version

        # VERSION equal to the newest tag is both the normal start of a release and
        # what a rerun after a pushed tag looks like. What tells them apart is whether
        # main has come back into developer yet: while it has not, this run finishes
        # the release that is out (release workflow, sync, install) instead of bumping
        # a second version nobody asked for.
        self._do("git", "fetch", "origin", "main")
        if not self._main_is_in_developer():
            self.log(f"   v{version} is tagged and main is not back in {self.branch} yet: "
                     "finishing that release")
            return version
        target = compute_next_version(version, bump)
        try:
            modified = bump_version_files(self.repo, target, notes)
        except ValueError as exc:
            raise ShipStop(self._step, str(exc)) from None
        preflight = self.run([sys.executable, str(self.repo / "03-INFRA" / "scripts" / "nexgen_core" / "release.py"), "preflight"], self.repo)
        if preflight.returncode != 0:
            self._do("git", "checkout", "--", *(str(p.relative_to(self.repo)) for p in modified))
            last = (preflight.stderr or preflight.stdout).strip().splitlines()
            raise ShipStop(self._step, f"preflight: {last[-1] if last else 'failed'} (bump undone)")
        self._do("git", "add", *(str(p.relative_to(self.repo)) for p in modified))
        self._do("git", "commit", "-q", "-m", f"Release v{target}")
        self._do("git", "push", "-q", "origin", self.branch)
        self.log(f"   bumped {version} -> {target}")
        return target

    def _merge_point(self) -> str | None:
        """Where the release continues, when there is nothing left to merge into main.

        Two ways to be there. The release commit is already on main (a rerun after
        the merge), or main already carries this branch's tree, which is what
        sync-developer leaves behind: developer is 'ahead' only by the merge of
        main, a pull request would change no file, GitHub opens it anyway, and the
        release looped on empty pull requests (#124, #125 on 2026-10-17).
        """
        self._do("git", "fetch", "origin", "main")
        head = self._do("git", "rev-parse", "HEAD")
        merged = self._do("git", "rev-parse", "origin/main")
        if self.run(["git", "merge-base", "--is-ancestor", head, "origin/main"], self.repo).returncode == 0:
            self.log("   already merged into main: resuming after the merge")
            return merged
        if self.run(["git", "diff", "--quiet", "origin/main", head], self.repo).returncode == 0:
            self.log("   main already carries this branch's tree: no pull request to open")
            return merged
        return None

    def _open_pull_request(self, version: str) -> int:
        self._enter("pull request")
        existing = json.loads(self._do(
            "gh", "pr", "list", "--base", "main", "--head", self.branch,
            "--state", "open", "--json", "number",
        ) or "[]")
        if existing:
            number = int(existing[0]["number"])
            self.log(f"   reusing #{number}")
            return number
        url = self._do(
            "gh", "pr", "create", "--base", "main", "--head", self.branch,
            "--title", f"Release v{version}",
            "--body", f"Release v{version}. Notes in CHANGELOG.md.",
        )
        number = int(url.rstrip("/").rsplit("/", 1)[-1])
        self.log(f"   opened #{number}")
        return number

    def _required_checks(self) -> set[str] | None:
        """The checks main's branch protection requires, or None when GitHub will not say.

        That list is the repository's own answer to "what may block a merge", and
        whatever is on it (`engine-tests-windows` too, about twenty minutes) is waited
        for. The rule itself lives in `nexgen_core/release_checks.py`, where
        release.yml reads the same one.
        """
        return required_checks(self.repo, self.run)

    def _required_verdict(self, checks: dict[str, dict], required: set[str], what: str) -> str | None:
        """None while a required check is missing or still running; 'green' when all of them passed."""
        state, detail = verdict(checks, required)
        if state == "missing":
            return None
        if state == "failed":
            raise ShipStop(self._step, f"failing {what}: " + ", ".join(detail))
        return "green"

    def _checks_verdict(self, number: int, head: str) -> str | None:
        data = json.loads(self._do("gh", "pr", "view", str(number), "--json", "headRefOid,statusCheckRollup"))
        if data.get("headRefOid") != head:
            return None  # GitHub has not seen the pushed head yet
        rollup = data.get("statusCheckRollup") or []
        if not rollup:
            return None
        by_name = checks_by_name(rollup)
        required = self._required_checks()
        if required is None:
            # No branch protection to read: every check the run reports counts, and the
            # lane guard keeps its old exception.
            required = {name for name in by_name if not any(ignored in name for ignored in IGNORED_CHECKS)}
        return self._required_verdict(by_name, required, "checks")

    def _pull_request_tree(self, number: int) -> str | None:
        """The tree GitHub built and tested for this pull request (`refs/pull/<n>/merge`), or None.

        Asked before the merge: that ref is what the checks ran on, and it is
        deleted when the pull request is merged.
        """
        ref = self.run(["gh", "api", f"repos/{{owner}}/{{repo}}/git/ref/pull/{number}/merge"], self.repo)
        if ref.returncode != 0:
            return None
        sha = (_answer(ref.stdout) or {}).get("object", {}).get("sha")
        if not sha:
            return None
        commit = self.run(["gh", "api", f"repos/{{owner}}/{{repo}}/commits/{sha}"], self.repo)
        if commit.returncode != 0:
            return None
        return (_answer(commit.stdout) or {}).get("commit", {}).get("tree", {}).get("sha") or None

    def _tree_of(self, revision: str) -> str:
        """The tree one commit carries, as this checkout knows it."""
        return self._do("git", "rev-parse", f"{revision}^{{tree}}")

    def _publish_status(self, sha: str, state: str, description: str) -> None:
        """One commit status on the pull request head: how this machine's own proof went."""
        self._do("gh", "api", f"repos/{{owner}}/{{repo}}/statuses/{sha}", "--method", "POST",
                 "-f", f"state={state}", "-f", f"context={SMOKE_CONTEXT}", "-f", f"description={description}",
                 what="publishing this machine's smoke status")

    def _smoke_status(self, sha: str) -> None:
        """The real smoke of the candidate checkout, run here and recorded on the pull request.

        The checks on GitHub know nothing about this machine's vault, launchers and
        CLIs: the smoke is the proof they cannot give, so it runs while they run and
        its verdict is published as a commit status. A failure is published too, and
        nothing is merged.
        """
        self._enter("smoke on this machine")
        script = self.repo / "03-INFRA" / "scripts" / "smoke.py"
        started = time.monotonic()
        smoke = self.run([sys.executable, str(script)], self.repo)
        spent = int(time.monotonic() - started)
        passed = smoke.returncode == 0
        self._publish_status(sha, "success" if passed else "failure",
                             f"{'passed' if passed else 'failed'} in {spent}s on this machine")
        if not passed:
            last = (smoke.stdout or smoke.stderr).strip().splitlines()
            raise ShipStop(self._step, f"the smoke on this machine failed ({last[-1] if last else smoke.returncode}); "
                                       f"it is on the pull request as `{SMOKE_CONTEXT}`, and nothing was merged")

    def _merge(self, number: int) -> tuple[str, str | None]:
        """Merge the pull request: the commit on main, and the tree its checks proved (or None)."""
        self._enter(f"checks on #{number}")
        head = self._do("git", "rev-parse", "HEAD")
        self._smoke_status(head)  # this machine's proof, while the checks run on GitHub
        self._wait(lambda: "seen" if pr_head_visible(self.repo, number, head, self.run) else None,
                   "GitHub to see the pushed head")
        if self._required_checks():
            # `gh pr checks --required --watch` exits 0 only when every required check
            # passed; with no protection it would show nothing and exit green, so that
            # case keeps the strict reading of every check the run reports.
            ok, detail = pr_required_checks(self.repo, number, self.run)
            if not ok:
                raise ShipStop(self._step, detail)
            self.log(f"   {detail}")
        # The CLI judges only the required checks it can already see: a moment after the
        # push the head carries this machine's smoke and nothing else, and it says green
        # (v3.1.5). Every required check must have answered on this very head.
        self._wait(lambda: self._checks_verdict(number, head), "the pull request checks")
        tested = self._pull_request_tree(number)  # before the merge: that ref goes with it
        self._enter("merge")
        self._do("gh", "pr", "merge", str(number), "--merge", what="merge")
        self._do("git", "fetch", "origin", "main")
        merged = self._do("git", "rev-parse", "origin/main")
        if self.run(["git", "merge-base", "--is-ancestor", head, merged], self.repo).returncode != 0:
            raise ShipStop(self._step, f"origin/main {merged[:8]} does not contain the release commit {head[:8]}")
        return merged, tested

    def _run_verdict(self, query: Sequence[str], branch: str = "") -> str | None:
        runs = json.loads(self._do(*query) or "[]")
        if branch:
            runs = [r for r in runs if r.get("headBranch") == branch]
        if not runs:
            return None
        run = runs[0]
        if run.get("status") != "completed":
            return None
        if run.get("conclusion") != "success":
            return f"failed:{run.get('databaseId')}"
        return f"ok:{run.get('databaseId')}"

    def _commit_checks(self, sha: str) -> dict[str, dict]:
        """Every check GitHub reports for one commit, by name; empty when it cannot be read."""
        return commit_checks(self.repo, sha, self.run)

    def _wait_main_ci(self, sha: str, tested_tree: str | None = None) -> None:
        """Wait for the required checks on the commit on main, the one the tag will name.

        The release workflow judges that commit, not the pull request, and gives up
        after fifteen minutes; `engine-tests-windows` takes about twenty on main, so
        a tag cut at once failed its first run (v3.1.5). Waiting here means the
        workflow finds every check answered.
        """
        if tested_tree and self._tree_of(sha) == tested_tree:
            self.log("   the merge carries the tree the checks passed")
            # This machine's proof has to be on the tagged commit too, or the wait is for
            # a status that never comes (v2.16.4). Same tree, same verdict.
            self._publish_status(sha, "success", "the pull request's tree, whose smoke passed on this machine")
        self._enter(f"CI on main {sha[:8]}")
        required = self._required_checks()
        if required:
            self._wait(lambda: self._required_verdict(self._commit_checks(sha), required, "required checks on main"),
                       "the required checks on main")
            return
        # Nothing to read: the workflow run on the merge commit is the strict, old reading.
        query = ("gh", "run", "list", "--commit", sha, "--workflow", "ci.yml", "--limit", "1",
                 "--json", "databaseId,status,conclusion")
        verdict = self._wait(lambda: self._run_verdict(query), "the CI on main")
        if verdict.startswith("failed"):
            raise ShipStop(self._step, f"CI on main failed (run {verdict.split(':')[1]})")

    def _main_is_in_developer(self) -> bool:
        """True when origin/main is already an ancestor of origin/<branch>: the previous release came back."""
        merged_in = self.run(["git", "merge-base", "--is-ancestor", "origin/main", f"origin/{self.branch}"], self.repo)
        return merged_in.returncode == 0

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

    def _wait_release(self, tag: str) -> None:
        self._enter("release workflow")
        query = ("gh", "run", "list", "--workflow", "release.yml", "--limit", "5",
                 "--json", "databaseId,status,conclusion,headBranch")
        verdict = self._wait(lambda: self._run_verdict(query, tag), "the release workflow")
        if verdict.startswith("failed"):
            # The one known transient: the workflow can look for the green CI
            # on main a moment before GitHub reports it. One rerun, no more.
            run_id = verdict.split(":")[1]
            self.log(f"   run {run_id} failed, rerunning once")
            self._do("gh", "run", "rerun", run_id)
            self.sleep(self.poll_seconds)
            verdict = self._wait(lambda: self._run_verdict(query, tag), "the release workflow rerun")
            if verdict.startswith("failed"):
                raise ShipStop(self._step, f"release workflow failed twice (run {run_id})")
        info = json.loads(self._do("gh", "release", "view", tag, "--json", "isDraft,assets"))
        if info.get("isDraft") or not info.get("assets"):
            raise ShipStop(self._step, f"{tag} is published as a draft or without assets")

    def _sync_developer(self, merged: str) -> None:
        self._enter("sync developer")

        def synced() -> str | None:
            self._do("git", "fetch", "origin", self.branch)
            ok = self.run(["git", "merge-base", "--is-ancestor", merged, f"origin/{self.branch}"], self.repo)
            return "ok" if ok.returncode == 0 else None

        self._wait(synced, "sync-developer to merge main back")
        self._do("git", "merge", "--ff-only", f"origin/{self.branch}", what="fast-forward to origin")

    def _install(self, version: str) -> None:
        """This machine's half of the release: `release_install` owns the steps, ship the step name."""
        self._enter("install")
        installer = Installer(engine_root=self.engine_root, repo=self.repo, run=self.run, log=self.log,
                              sleep=self.sleep, poll_seconds=self.poll_seconds, install_log=self.install_log)
        try:
            installer.install(version)
        except InstallProblem as problem:
            raise ShipStop(self._step, str(problem)) from None

    def ship(self, bump: str, notes: str = "", install: bool = False) -> str:
        version = self._prepare(bump, notes)
        merged = self._merge_point()
        tested: str | None = None
        if merged is None:
            number = self._open_pull_request(version)
            merged, tested = self._merge(number)
        self._wait_main_ci(merged, tested)
        tag = self._tag(version, merged)
        self._wait_release(tag)
        self._sync_developer(merged)
        if install:
            self._install(version)
        return tag


def _checkout_of_cwd() -> Path | None:
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False, timeout=30,
        **no_window_kwargs(),
    )
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else None


def main(argv: Sequence[str] | None = None) -> int:
    from nexgen_core import maintainer

    parser = argparse.ArgumentParser(prog="nexgen release ship", description=t(__doc__.splitlines()[0]))
    parser.add_argument("bump", nargs="?", default="patch", help=t("patch, minor, major or X.Y.Z (ignored if VERSION is already bumped)"))
    parser.add_argument("--notes", default="", help=t("one line added on top of the Unreleased notes"))
    parser.add_argument("--install", action="store_true", help=t("also run 'nexgen update --yes' and doctor on this machine"))
    parser.add_argument("--repo", type=Path, default=None, help=t("the development checkout (default: the git repository of the current directory)"))
    parser.add_argument("--poll", type=float, default=30.0, help=t("seconds between polls"))
    args = parser.parse_args(argv)

    refused = maintainer.refusal()
    if refused:
        # Shipping publishes a signed release, and it runs only on a registered maintainer machine. The page
        # that explains the command stays readable anywhere: only running it is refused.
        print(refused, file=sys.stderr)
        return 1

    engine_root = resolve_engine_root()
    repo = args.repo.resolve() if args.repo else _checkout_of_cwd()
    if repo is None or not (repo / "03-INFRA" / "scripts" / "nexgen_core" / "release.py").is_file():
        print("STOP start: run it from a NeXgen Engine development checkout (or pass --repo)", file=sys.stderr)
        return 1
    if repo == engine_root.resolve().parent:
        # The installed copy only ever moves to released tags; releasing from it
        # would bump and push from the tree the updater owns.
        print("STOP start: this is the installed engine, not a development checkout", file=sys.stderr)
        return 1
    shipper = Shipper(repo=repo, engine_root=engine_root, poll_seconds=args.poll)
    try:
        tag = shipper.ship(args.bump, args.notes, args.install)
    except ShipStop as stop:
        print(f"STOP {stop.step}: {stop.reason}", file=sys.stderr)
        return 1
    print(f"OK {tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
