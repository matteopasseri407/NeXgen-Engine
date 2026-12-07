"""Which git remotes the engine may use, and which names are safe to hand to git.

One job: decide where a vault may be published. It normalises remote URLs, finds the
remotes that point at the engine's own public repository (the vault is private and
must never reach it), validates remote and branch names so none can become a git
option, and resolves the authoritative remote and mirrors from the environment or
`sync/remotes.yaml`.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from nexgen_core import git_ops_run
from nexgen_core.processes import no_window_kwargs

logger = logging.getLogger(__name__)


#: The engine's own public repository. The vault holds private notes; it must never be published
#: to it. Forks add their own through NEXGEN_ENGINE_UPSTREAMS (comma-separated `host/owner/name`).
ENGINE_UPSTREAMS = ("github.com/matteopasseri407/nexgen-engine",)

_SCP_URL = re.compile(r"^(?:[^@/\s]+@)?(?P<host>[^:/\s]+):(?P<path>.+)$")


def normalize_remote_url(url: str) -> str:
    """`host/owner/name`, lower-case, without scheme, credentials, port or `.git`.

    The same repository is spelled `https://github.com/o/r.git`, `git@github.com:o/r` and
    `ssh://git@github.com:22/o/r/`; a comparison on the raw string recognises one of them.
    """
    text = url.strip()
    if "://" in text:
        parts = urlsplit(text)
        host, path = parts.hostname or "", parts.path
    else:
        scp = _SCP_URL.match(text)
        if scp is None:
            return text.lower()
        host, path = scp.group("host"), scp.group("path")
    path = path.strip("/")
    path = path.removesuffix(".git").rstrip("/")
    return f"{host}/{path}".lower()


def _engine_upstreams() -> set[str]:
    extra = os.environ.get("NEXGEN_ENGINE_UPSTREAMS", "")
    return {normalize_remote_url(u) for u in (*ENGINE_UPSTREAMS, *extra.split(",")) if u.strip()}


def engine_upstream_remotes(repo_dir: Path, names: list[str] | None = None) -> list[tuple[str, str]]:
    """(remote, url) for each remote of `repo_dir` (all of them unless `names`) that is the engine's repository.

    Both the fetch and the push address count: a remote whose push address was pointed
    somewhere else on purpose still names where the vault could be published.
    """
    listed = git_ops_run.run_git(repo_dir, "remote")
    remotes = [line.strip() for line in listed.stdout.splitlines() if line.strip()] if listed.returncode == 0 else []
    if names is not None:
        remotes = [r for r in remotes if r in names]
    engine = _engine_upstreams()
    found: list[tuple[str, str]] = []
    for name in remotes:
        for flag in ((), ("--push",)):
            res = git_ops_run.run_git(repo_dir, "remote", "get-url", *flag, name)
            url = res.stdout.strip()
            if res.returncode == 0 and url and normalize_remote_url(url) in engine:
                found.append((name, url))
                break
    return found


def _is_safe_remote_name(name: str) -> bool:
    """A git remote NAME, not a URL: no leading dash, no spaces, no control chars."""
    if not name or name.startswith("-") or name in ("local", "none"):
        # local/none are engine modes handled elsewhere, not real remotes
        return name in ("local", "none")
    return bool(re.fullmatch(r"[A-Za-z0-9._/-]+", name))


def _is_safe_branch(branch: str) -> bool:
    """Branch names must not become git options. Uses git check-ref-format when available."""
    if not branch or branch.startswith("-") or ".." in branch:
        return False
    if not re.fullmatch(r"[A-Za-z0-9._/+-]+", branch):
        return False
    try:
        probe = subprocess.run(
            ["git", "check-ref-format", "--branch", branch],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5, check=False,
            **no_window_kwargs(),
        )
        return probe.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True


def _is_remote_url(value: str) -> bool:
    return "://" in value or value.startswith("git@") or _SCP_URL.match(value) is not None


def assert_safe_git_refs(remote: str, branch: str) -> None:
    """Fail-closed validation for refs coming from remotes.yaml or env."""
    if _is_remote_url(remote):
        raise ValueError(f"remote must be a remote name, not a URL: {remote!r}")
    if not _is_safe_remote_name(remote) and remote not in ("local", "none"):
        raise ValueError(f"unsafe git remote name: {remote!r}")
    if not _is_safe_branch(branch):
        raise ValueError(f"unsafe git branch name: {branch!r}")


def resolve_remotes(vault_data: Path) -> tuple[str, list[str]]:
    """Resolves the authoritative remote and mirrors from the environment or sync/remotes.yaml."""
    env_remote = os.environ.get("KNOWLEDGE_VAULT_REMOTE")
    env_mirrors = os.environ.get("KNOWLEDGE_VAULT_MIRRORS")

    auth_remote = "origin"
    mirrors: list[str] = []

    remotes_file = vault_data / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml"
    if remotes_file.is_file():
        try:
            data = yaml.safe_load(remotes_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                auth_remote = str(data.get("authoritative_remote", "origin"))
                raw_mirrors = data.get("mirrors", [])
                if isinstance(raw_mirrors, list):
                    mirrors = [str(m) for m in raw_mirrors if str(m).strip()]
        except (OSError, ValueError, yaml.YAMLError) as exc:  # noqa: BLE001 - corrupt remotes.yaml falls back to origin
            logger.debug("ignoring unreadable remotes.yaml %s (%s)", remotes_file, type(exc).__name__)

    # Override from environment variables
    if env_remote:
        auth_remote = env_remote.strip()
    if env_mirrors:
        mirrors = [m.strip() for m in env_mirrors.split(",") if m.strip()]

    if not _is_safe_remote_name(auth_remote) and auth_remote not in ("local", "none"):
        logger.warning("unsafe authoritative_remote %r, keeping it so downstream validation blocks the cycle", auth_remote)
    safe_mirrors = [m for m in mirrors if _is_safe_remote_name(m)]
    if len(safe_mirrors) != len(mirrors):
        logger.warning("dropping %d unsafe mirror name(s)", len(mirrors) - len(safe_mirrors))
    return auth_remote, safe_mirrors
