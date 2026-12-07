"""What the update asks of the repositories: where they are, whether they are clean, and the engine pin.

One job: the checks and lookups on the engine and Vault repositories that come before and after a merge. Each
function takes the `updater` module's view first and calls back through it, so a test that replaces
`updater._git` or `updater._assert_clean` still replaces it here. `updater.py` keeps the names as thin wrappers.
"""
from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path

from nexgen_core import update_channel
from nexgen_core.i18n import t
from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_home
from nexgen_core.release_trust import BAD, UNTRUSTED, TagVerdict
from nexgen_core.updater_errors import UpdateError, UpdateRefused


def tree_entry(u, engine_repo: Path) -> list[str]:
    """The merged tree's own front door: the interpreter plus the CLI
    dispatcher living inside the checkout being installed.

    Post-merge provisioning (apply, doctor, vault push) goes through this
    and never through a PATH shim. That is what makes deleting the
    transitional `.sh`/`.ps1` launchers safe in a single release: after the
    merge removes them, a PATH lookup could dangle on a dead symlink, while
    this path is the package itself -- if it is missing the tree is corrupt
    and the update fails closed before anything moves.
    """
    entry = engine_repo / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py"
    if not entry.is_file():
        raise UpdateError(f"engine checkout is missing its command entry: {entry}")
    return [sys.executable, str(entry)]


def git_root(u, candidate: Path, *, label: str) -> Path:
    candidate = candidate.expanduser().resolve()
    if not candidate.exists():
        raise UpdateError(t("{label} path does not exist: {path}", label=label, path=candidate))
    lookup = candidate if candidate.is_dir() else candidate.parent
    probe = u._run(
        ["git", "-C", str(lookup), "rev-parse", "--show-toplevel"],
        cwd=lookup,
        check=False,
    )
    if probe.returncode != 0:
        raise UpdateError(t("{label} is not inside a Git repository: {path}", label=label, path=candidate))
    return Path(probe.stdout.strip()).resolve()


def changelog_between(u, engine_repo: Path, current: str, target: str) -> str:
    changelog = u._git(engine_repo, "show", f"{target}:CHANGELOG.md").stdout
    current_v = update_channel.version_tuple(current)
    target_v = update_channel.version_tuple(target)
    matches = list(u.CHANGELOG_HEADING.finditer(changelog))
    sections: list[str] = []
    for index, match in enumerate(matches):
        version = update_channel.version_tuple(match.group(1))
        if current_v < version <= target_v:
            end = matches[index + 1].start() if index + 1 < len(matches) else len(changelog)
            sections.append(changelog[match.start():end].strip())
    if not sections:
        raise UpdateError(f"CHANGELOG.md has no entry between v{current} and {target}")
    return "\n\n".join(sections)


def assert_clean(u, repo: Path, *, label: str) -> None:
    status = u._git(repo, "status", "--porcelain=v1", "--untracked-files=normal").stdout.strip()
    if status:
        sample = "\n".join(status.splitlines()[:8])
        raise UpdateError(
            f"{label} repository is dirty; commit or stash your work yourself before updating:\n{sample}"
        )


def assert_attached_branch(u, engine_repo: Path) -> None:
    branch = u._git(engine_repo, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    if branch.returncode != 0 or not branch.stdout.strip():
        raise UpdateError("engine checkout is detached; attach it to its normal branch before updating")


def is_ancestor(u, engine_repo: Path, target: str) -> bool:
    relation = u._git(
        engine_repo,
        "merge-base",
        "--is-ancestor",
        "HEAD",
        target,
        check=False,
    )
    return relation.returncode == 0


def assert_fast_forward(u, engine_repo: Path, target: str) -> None:
    if not u._is_ancestor(engine_repo, target):
        raise UpdateError(
            f"{target} is not a fast-forward from the current engine branch; "
            "resolve local branch history manually"
        )


def assert_merge_identity(u, engine_repo: Path) -> None:
    identity = u._git(engine_repo, "var", "GIT_COMMITTER_IDENT", check=False)
    if identity.returncode != 0:
        raise UpdateError(
            "the single-clone update needs a Git user.name and user.email to "
            "preserve local data commits in a merge"
        )


def assert_mergeable(u, engine_repo: Path, data_repo: Path, target: str, *, split_topology: bool) -> None:
    """The state the merge needs. Checked once early, for a clear refusal, and
    again under the host lock, because a guard cycle may have run in between."""
    u._assert_attached_branch(engine_repo)
    u._assert_clean(engine_repo, label="engine")
    if split_topology:
        u._assert_clean(data_repo, label="data")
        u._assert_fast_forward(engine_repo, target)
    elif not u._is_ancestor(engine_repo, target):
        u._assert_merge_identity(engine_repo)


def lost_commits(u, engine_repo: Path, previous_head: str, *, target: str) -> list[str]:
    """The non-merge commits since `previous_head` that `target` does not carry.

    A listing git refuses raises instead of answering "nothing to lose": that empty
    answer is how a reset erased what a person had committed during the update, and
    what the moving channels got when they handed git their display label here.
    """
    listed = u._git(engine_repo, "rev-list", "--no-merges", f"{previous_head}..HEAD", "--not", target, check=False)
    if listed.returncode:
        raise UpdateError(
            "git rev-list could not answer whether commits made on the engine would be lost "
            f"({(listed.stderr or listed.stdout).strip() or listed.returncode}); "
            "not resetting: safety cannot be proven"
        )
    return listed.stdout.split()


def release_verdict(u, engine_repo: Path, target: str) -> TagVerdict:
    """Verifies the release tag against the anchor in the installed tree.

    A wrong or foreign signature is refused here, in every mode and for
    ``--check`` too: reporting "update available" for a release that no
    installed copy would accept is worse than saying so. What to do about a
    release that cannot be verified at all is the caller's policy.
    """
    verdict = u.verify_release_tag(engine_repo, target)
    if verdict.status in (BAD, UNTRUSTED):
        raise UpdateRefused(
            f"release {target} is not signed by a trusted release key: {verdict.detail}. "
            "Nothing was installed. If this is a legitimate release, the maintainer has to publish "
            "it with a key the installed copies pin (see SECURITY.md, 'Release signatures')"
        )
    return verdict


def commit_split_pin(
    u,
    *,
    pin_file: Path,
    target_head: str,
    target: str,
    data_repo: Path,
    entry: list[str],
) -> None:
    from nexgen_core.vault_readonly import readonly_reason

    if readonly_reason(data_repo):
        # The pin lives in the Vault, and this machine reads the Vault rather than
        # writing it: publishing from here is the one thing the role forbids. The
        # clone that owns the worktree publishes it; this machine still runs the
        # release it just installed.
        print("The engine pin is not published from this machine: it reads the Vault, and its notes are written with the vault-library.")
        return
    try:
        atomic_write_text(pin_file, f"{target_head}\n")
    except OSError as exc:
        raise UpdateError(f"cannot update engine pin {pin_file}: {exc}") from exc
    relative_pin = pin_file.relative_to(data_repo).as_posix()
    result = u._run(
        [
            *entry,
            "vault",
            "push",
            "-m",
            f"Pin NeXgen Engine to {target}",
            "--",
            relative_pin,
        ],
        cwd=data_repo,
        check=False,
        capture=False,
    )
    if result.returncode != 0:
        raise UpdateError("nexgen vault push could not commit and publish the updated engine pin")
    try:
        published_pin = pin_file.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise UpdateError(f"cannot verify engine pin {pin_file}: {exc}") from exc
    if published_pin != target_head:
        raise UpdateError("engine pin does not match the installed release after nexgen vault push")
    u._assert_clean(data_repo, label="data")


def current_version(engine_repo: Path) -> str:
    value = (engine_repo / "VERSION").read_text(encoding="utf-8").strip()
    update_channel.version_tuple(value)
    return value


def resolve_repositories(u, environ: Mapping[str, str], *, script: Path) -> tuple[Path, Path]:
    engine_hint = environ.get("AGENT_ENGINE_ROOT")
    if engine_hint:
        engine_repo = u._git_root(Path(engine_hint), label="AGENT_ENGINE_ROOT")
    else:
        engine_repo = u._git_root(script.resolve(), label="engine script")

    if not (engine_repo / "VERSION").is_file() or not (engine_repo / "03-INFRA").is_dir():
        raise UpdateError(f"not a complete NeXgen Engine clone: {engine_repo}")

    data_hint = environ.get("AGENT_VAULT_DATA") or environ.get("KNOWLEDGE_VAULT_PATH")
    if data_hint:
        data_repo = u._git_root(Path(data_hint), label="vault data path")
    else:
        home_hint = environ.get("HOME") or environ.get("USERPROFILE")
        default_home = Path(home_hint).expanduser() if home_hint else resolve_home()
        default_data = default_home / "KnowledgeVault"
        if default_data.resolve() == engine_repo or (default_data / ".git").exists():
            data_repo = u._git_root(default_data, label="default KnowledgeVault")
        else:
            data_repo = engine_repo
    return engine_repo, data_repo
