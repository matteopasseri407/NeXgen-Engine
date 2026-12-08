"""The CI proof behind the nightly and beta channels: what GitHub says about a commit.

One job: read the full-suite status and the required check runs of a commit, through `gh` when it is there and the
public API otherwise. Each function takes the `update_channel` module's view first and calls back through it, so a
test that replaces `update_channel._api_get` or `_https_api` still replaces it; `update_channel.py` keeps the names.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

from nexgen_core.processes import no_window_kwargs
from nexgen_core.update_channel_errors import ChannelError


def parse_json(u, text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ChannelError(f"the GitHub API answered with something that is not JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise ChannelError("the GitHub API answered with an unexpected shape")
    return data


def https_api(u, path: str) -> dict:
    request = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "nexgen-engine"},
    )
    try:
        with urllib.request.urlopen(request, timeout=u.API_TIMEOUT_SECONDS) as answer:
            return u._parse_json(answer.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ChannelError(f"the GitHub API could not be reached anonymously ({exc})") from exc


def api_get(u, path: str) -> dict:
    """`gh` when it is there (it carries the user's auth), the public API otherwise.

    A `gh` that is installed but not logged in must not hide the answer a
    public repository gives anyway, so its failure falls through.
    """
    gh = shutil.which("gh")
    if gh:
        done = subprocess.run(
            [gh, "api", path], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=u.API_TIMEOUT_SECONDS, check=False,
            stdin=subprocess.DEVNULL, env={**os.environ, **u.NONINTERACTIVE_ENV},
            **no_window_kwargs(),
        )
        if done.returncode == 0:
            return u._parse_json(done.stdout)
    return u._https_api(path)


def full_suite_state(u, slug: str, sha: str) -> str:
    """The state the full nightly suite published for this commit: success, failure, pending, or ''.

    Only the `full-suite` context counts. GitHub's own "Verified" badge is never
    consulted anywhere in this module: a moving-branch commit is trusted because
    the install's pinned keys signed it, and proved because the suite that ran
    Windows and Linux published a green status on it.
    """
    payload = u._api_get(f"repos/{slug}/commits/{sha}/status")
    statuses = payload.get("statuses")
    for status in statuses if isinstance(statuses, list) else []:
        if isinstance(status, dict) and status.get("context") == u.FULL_SUITE_CONTEXT:
            return str(status.get("state") or "")
    return ""


def check_run_conclusions(u, slug: str, sha: str) -> dict[str, str]:
    """Latest conclusion per check-run name ('' while running); a skipped run proves nothing."""
    payload = u._api_get(f"repos/{slug}/commits/{sha}/check-runs?per_page=100")
    runs = payload.get("check_runs")
    if not isinstance(runs, list):
        raise ChannelError("the GitHub API answered without a check-run list")
    conclusions: dict[str, str] = {}
    for run in runs:  # newest first: the first entry per name that ran is the one that counts
        if not isinstance(run, dict):
            continue
        name = str(run.get("name") or "")
        if name and conclusions.get(name, "skipped") == "skipped":
            conclusions[name] = str(run.get("conclusion") or "")
    return conclusions


def checks_missing(u, slug: str, sha: str, required: tuple[str, ...]) -> list[str]:
    """Which required CI checks this commit has not passed, empty when it passed them all."""
    conclusions = u.check_run_conclusions(slug, sha)
    return [
        f"{name}={conclusions.get(name) or 'not finished'}"
        for name in required
        if conclusions.get(name) != "success"
    ]


def full_suite_shas(
    u,
    slug: str,
    *,
    branch: str,
    limit: int,
) -> list[str]:
    """Commits of `branch` with a green `full-suite` status, newest first.

    The status, not the run: GitHub runs `schedule` only on the default branch,
    so reading the event would report `main` every night while the branch a
    machine follows stayed unproved. One status read per candidate commit, and
    the list is capped by `limit`: this runs from a machine's update cycle, and
    an API budget spent walking history is a budget spent for nothing.
    """
    listed = u._api_get(f"repos/{slug}/commits?sha={branch}&per_page={limit}")
    commits = listed.get("commits")
    if not isinstance(commits, list):
        raise ChannelError("the GitHub API answered without a commit list")
    verified: list[str] = []
    for entry in commits:
        sha = entry.get("sha") if isinstance(entry, dict) else None
        if sha and u.full_suite_state(slug, str(sha)) == "success":
            verified.append(str(sha))
    return verified
