"""Pinning del comportamento attuale di git_ops prima dello split.

Solo repo git finti in tmp_path creati con git init, mai repo veri,
mai push, mai fetch di rete, mai modifiche fuori tmp. Fissa:
inspect_git_state su repo finto stabile, quarantine su commit
divergente finto stabile, publish che rifiuta senza remote con
errore chiaro, firme pubbliche invariate.
"""
from __future__ import annotations

import inspect
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import git_ops  # noqa: E402
from nexgen_core.git_ops import GitState  # noqa: E402


def _run_git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True, timeout=30,
    )
    return proc.stdout.strip()


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(path)],
        check=True, capture_output=True, timeout=30,
    )
    _run_git(path, "config", "user.email", "test@example.com")
    _run_git(path, "config", "user.name", "Test")
    _run_git(path, "config", "commit.gpgsign", "false")
    return path


def _commit_file(repo: Path, relpath: str, content: str, message: str) -> str:
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _run_git(repo, "add", relpath)
    _run_git(repo, "commit", "-q", "-m", message)
    return _run_git(repo, "rev-parse", "HEAD")


def _make_diverged_repo(path: Path) -> tuple[Path, str, str, str]:
    """Repo finto con main e origin/main veramente divergenti, tutto locale.

    Nessun remote configurato: refs/remotes/origin/main e' creato con
    update-ref, quindi nessun fetch/push di rete puo' partire.
    """
    repo = _init_repo(path)
    base = _commit_file(repo, "base.md", "base\n", "base")
    local_head = _commit_file(repo, "locale.md", "locale\n", "commit locale")
    _run_git(repo, "branch", "laterale", base)
    _run_git(repo, "checkout", "-q", "laterale")
    side_head = _commit_file(repo, "remoto.md", "remoto\n", "commit lato remoto")
    _run_git(repo, "checkout", "-q", "main")
    _run_git(repo, "branch", "-D", "laterale")
    _run_git(repo, "update-ref", "refs/remotes/origin/main", side_head)
    assert _run_git(repo, "remote") == ""
    merge_base = _run_git(repo, "merge-base", "main", "origin/main")
    assert merge_base == base
    assert local_head != side_head
    return repo, base, local_head, side_head


def test_inspect_git_state_su_repo_finto_stabile(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "inspect-finto")
    _commit_file(repo, "note.md", "appunto\n", "seed")
    assert _run_git(repo, "remote") == ""
    first = git_ops.inspect_git_state(repo)
    assert first.state == GitState.REMOTE_MISSING
    assert first.branch == "main"
    assert "origin" in first.message.lower()
    assert first.message.strip() != ""
    assert first.allows_apply is False
    second = git_ops.inspect_git_state(repo)
    assert second == first
    local_only = git_ops.inspect_git_state(repo, remote="local")
    assert local_only.state == GitState.LOCAL_ONLY
    assert local_only == git_ops.inspect_git_state(repo, remote="local")


def test_quarantine_su_commit_divergente_finto_stabile(tmp_path: Path) -> None:
    repo, _base, local_head, remote_head = _make_diverged_repo(tmp_path / "quarantena-finta")
    ok, q_branch, message = git_ops.quarantine_diverged_commits(repo)
    assert ok is True
    assert q_branch.startswith("quarantine/diverged-")
    assert message.strip() != ""
    assert _run_git(repo, "rev-parse", "HEAD") == remote_head
    assert _run_git(repo, "rev-parse", q_branch) == local_head
    assert q_branch in git_ops.list_quarantine_branches(repo)
    # Stessa fixture ricostruita: stesso esito di forma, HEAD riallineata.
    repo2, _b2, local2, remote2 = _make_diverged_repo(tmp_path / "quarantena-finta-bis")
    ok2, q_branch2, _msg2 = git_ops.quarantine_diverged_commits(repo2)
    assert ok2 is True
    assert q_branch2.startswith("quarantine/diverged-")
    assert _run_git(repo2, "rev-parse", "HEAD") == remote2
    assert _run_git(repo2, "rev-parse", q_branch2) == local2


def test_publish_rifiuta_senza_remote_con_errore_chiaro(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path / "publish-finto")
    _commit_file(repo, "note.md", "appunto\n", "seed")
    assert _run_git(repo, "remote") == ""
    head_before = _run_git(repo, "rev-parse", "HEAD")
    ok, message = git_ops.publish_changes(repo)
    assert ok is False
    assert "origin" in message.lower()
    assert message.strip() != ""
    assert _run_git(repo, "rev-parse", "HEAD") == head_before
    assert git_ops.list_quarantine_branches(repo) == []
    # Seconda corsa stabile: stesso rifiuto, nessun tocco fuori tmp.
    ok2, message2 = git_ops.publish_changes(repo)
    assert (ok2, message2) == (ok, message)
    assert _run_git(repo, "rev-parse", "HEAD") == head_before


def test_firme_pubbliche_invariate() -> None:
    assert list(inspect.signature(git_ops.inspect_git_state).parameters) == [
        "repo_dir", "expected_branch", "remote", "allow_offline",
    ]
    assert list(inspect.signature(git_ops.quarantine_diverged_commits).parameters) == [
        "repo_dir", "remote", "branch",
    ]
    assert list(inspect.signature(git_ops.publish_changes).parameters) == [
        "repo_dir", "branch", "remote", "mirrors", "commit_msg", "files_to_commit",
    ]
    public = {
        name for name, value in vars(git_ops).items()
        if callable(value) and not name.startswith("_")
        and getattr(value, "__module__", "").startswith(git_ops.__name__)
    }
    assert public == {
        "GitState", "GitStatusResult", "is_infra_file", "auto_commit_infra_files",
        "list_quarantine_branches", "quarantine_diverged_commits",
        "fast_forward_merge", "run_git", "normalize_remote_url",
        "engine_upstream_remotes", "assert_safe_git_refs", "resolve_remotes",
        "oldest_unpublished_commit_timestamp", "get_current_branch",
        "get_untracked_infra_files", "get_uncommitted_files",
        "check_conflicts_or_rebase", "inspect_git_state", "publish_changes",
    }


def test_run_git_returns_a_failed_result_instead_of_raising(tmp_path: Path, monkeypatch) -> None:
    from nexgen_core import git_ops_run

    repo = _init_repo(tmp_path / "run-git")
    assert git_ops.run_git is git_ops_run.run_git
    ok = git_ops.run_git(repo, "rev-parse", "--is-inside-work-tree")
    assert (ok.returncode, ok.stdout.strip()) == (0, "true")

    def no_git(*_a, **_k):
        raise FileNotFoundError("git not installed")

    monkeypatch.setattr(subprocess, "run", no_git)
    failed = git_ops.run_git(repo, "status")
    assert failed.returncode == 1 and failed.stdout == ""
    assert failed.stderr == "git not installed"


def test_the_remote_rules_live_in_git_ops_remote_and_stay_importable_from_git_ops() -> None:
    import pytest
    from nexgen_core import git_ops_remote

    for name in ("normalize_remote_url", "engine_upstream_remotes", "assert_safe_git_refs",
                 "resolve_remotes", "ENGINE_UPSTREAMS"):
        assert getattr(git_ops, name) is getattr(git_ops_remote, name)
    assert git_ops.normalize_remote_url("git@GitHub.com:Owner/Repo.git") == "github.com/owner/repo"
    assert git_ops.normalize_remote_url("ssh://git@github.com:22/o/r/") == "github.com/o/r"
    for remote, branch in (("https://example.com/x.git", "main"), ("-evil", "main"), ("origin", "--upload-pack=x")):
        with pytest.raises(ValueError):
            git_ops.assert_safe_git_refs(remote, branch)
    git_ops.assert_safe_git_refs("origin", "main")
    git_ops.assert_safe_git_refs("local", "main")


def test_inspect_git_state_stops_at_the_first_failing_step(tmp_path: Path) -> None:
    """Conflict, branch, dirty, missing remote, failed fetch, in that order, on fake local repos."""
    from nexgen_core import git_ops_state

    assert git_ops.inspect_git_state is git_ops_state.inspect_git_state
    assert git_ops.GitState is git_ops_state.GitState
    repo = _init_repo(tmp_path / "steps")
    _commit_file(repo, "note.md", "one\n", "seed")

    wrong = git_ops.inspect_git_state(repo, expected_branch="other")
    assert (wrong.state, wrong.branch) == (GitState.WRONG_BRANCH, "main")
    assert "'main'" in wrong.message and "'other'" in wrong.message

    (repo / "note.md").write_text("two\n", encoding="utf-8")
    dirty = git_ops.inspect_git_state(repo)
    assert (dirty.state, dirty.uncommitted_files) == (GitState.DIRTY, ["note.md"])
    _run_git(repo, "checkout", "--", "note.md")

    missing = git_ops.inspect_git_state(repo)
    assert missing.state is GitState.REMOTE_MISSING and "'origin'" in missing.message
    assert git_ops.inspect_git_state(repo, allow_offline=True).state is GitState.FRESH

    _run_git(repo, "remote", "add", "origin", str(tmp_path / "does-not-exist.git"))
    unreachable = git_ops.inspect_git_state(repo)
    assert unreachable.state is GitState.FETCH_FAILED and "origin/main" in unreachable.message
    assert git_ops.inspect_git_state(repo, allow_offline=True).state is GitState.FRESH

    (repo / ".git" / "MERGE_HEAD").write_text(_run_git(repo, "rev-parse", "HEAD") + "\n", encoding="utf-8")
    conflicted = git_ops.inspect_git_state(repo)
    assert conflicted.state is GitState.CONFLICTED and "merge" in conflicted.message


def _bare(path: Path) -> Path:
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(path)], check=True, capture_output=True, timeout=30)
    return path


def test_publish_pushes_ahead_work_and_never_overwrites_a_mirror_with_its_own_commits(tmp_path: Path) -> None:
    from nexgen_core import git_ops_publish

    assert git_ops.publish_changes is git_ops_publish.publish_changes
    assert git_ops.fast_forward_merge is git_ops_publish.fast_forward_merge
    origin, mirror = _bare(tmp_path / "origin.git"), _bare(tmp_path / "mirror.git")
    repo = _init_repo(tmp_path / "work")
    _commit_file(repo, "note.md", "one", "seed")
    _run_git(repo, "remote", "add", "origin", str(origin))
    _run_git(repo, "remote", "add", "backup", str(mirror))
    _run_git(repo, "push", "-q", "origin", "main")
    other = _init_repo(tmp_path / "other")
    _run_git(other, "remote", "add", "backup", str(mirror))
    _commit_file(other, "extra.md", "mirror only", "mirror-only commit")
    _run_git(other, "push", "-q", "backup", "main")

    (repo / "note.md").write_text("two", encoding="utf-8")
    ok, message = git_ops.publish_changes(
        repo, "main", "origin", mirrors=["backup"], commit_msg="edit note", files_to_commit=["note.md"],
    )

    assert ok is True and "backup" in message and "1" in message  # primary published, mirror left alone
    assert _run_git(origin, "log", "-1", "--format=%s", "main") == "edit note"
    assert _run_git(mirror, "log", "-1", "--format=%s", "main") == "mirror-only commit"
    again_ok, again = git_ops.publish_changes(repo, "main", "origin")
    assert again_ok is True and again  # nothing new to publish is still a success, with a message


def test_publish_stops_when_the_remote_moved_under_an_explicit_file_commit(tmp_path: Path) -> None:
    origin = _bare(tmp_path / "origin.git")
    repo = _init_repo(tmp_path / "work")
    _commit_file(repo, "note.md", "one", "seed")
    _run_git(repo, "remote", "add", "origin", str(origin))
    _run_git(repo, "push", "-q", "origin", "main")
    rival = tmp_path / "rival"
    subprocess.run(["git", "clone", "-q", str(origin), str(rival)], check=True, capture_output=True, timeout=30)
    _run_git(rival, "config", "user.email", "t@example.com")
    _run_git(rival, "config", "user.name", "T")
    _commit_file(rival, "rival.md", "theirs", "rival commit")
    _run_git(rival, "push", "-q", "origin", "main")

    (repo / "note.md").write_text("mine", encoding="utf-8")
    ok, message = git_ops.publish_changes(repo, "main", "origin", commit_msg="mine", files_to_commit=["note.md"])

    assert ok is False and "origin/main" in message
    assert _run_git(repo, "log", "-1", "--format=%s") == "mine"  # the selected commit stays local
    assert _run_git(origin, "log", "-1", "--format=%s", "main") == "rival commit"
    assert git_ops.list_quarantine_branches(repo) == []
