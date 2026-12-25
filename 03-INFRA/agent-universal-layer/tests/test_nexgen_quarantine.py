"""Unit tests for auto-commit of infra files, quarantine of diverged commits, and doctor checks."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import git_ops_run  # noqa: E402
from nexgen_core.checks.git_checks import check_quarantine_branches
from nexgen_core.git_ops import (
    auto_commit_infra_files,
    get_uncommitted_files,
    list_quarantine_branches,
    publish_changes,
    quarantine_diverged_commits,
)
from nexgen_core.report import Severity

pytestmark = pytest.mark.filterwarnings("ignore")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = "Test"
    env["GIT_AUTHOR_EMAIL"] = "test@example.com"
    env["GIT_COMMITTER_NAME"] = "Test"
    env["GIT_COMMITTER_EMAIL"] = "test@example.com"
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


def test_auto_commit_infra_files(tmp_path: Path) -> None:
    repo = tmp_path / "vault"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")

    infra_file = repo / "03-INFRA" / "mcp" / "manifest.yaml"
    infra_file.parent.mkdir(parents=True)
    infra_file.write_text("servers: {}", encoding="utf-8")

    note_file = repo / "notes" / "note.md"
    note_file.parent.mkdir(parents=True)
    note_file.write_text("# Note 1", encoding="utf-8")

    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial commit")

    # Modify both files without staging
    infra_file.write_text("servers:\n  test: full", encoding="utf-8")
    note_file.write_text("# Note 1 modified", encoding="utf-8")

    ok, committed = auto_commit_infra_files(repo)
    assert ok is True
    assert len(committed) == 1
    assert "03-INFRA/mcp/manifest.yaml" in committed[0].replace("\\", "/")

    # Infra file is committed, note file is still uncommitted
    dirty = get_uncommitted_files(repo)
    assert len(dirty) == 1
    assert "notes/note.md" in dirty[0].replace("\\", "/")


def test_quarantine_diverged_commits(tmp_path: Path) -> None:
    # 1. Setup bare remote
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)

    # 2. Clone A
    clone_a = tmp_path / "clone_a"
    subprocess.run(["git", "clone", str(remote), str(clone_a)], check=True)
    file_a = clone_a / "file.txt"
    file_a.write_text("base content\n", encoding="utf-8")
    _git(clone_a, "add", "file.txt")
    _git(clone_a, "commit", "-m", "base commit")
    _git(clone_a, "push", "origin", "main")

    # 3. Clone B
    clone_b = tmp_path / "clone_b"
    subprocess.run(["git", "clone", str(remote), str(clone_b)], check=True)

    # Clone A makes a commit and pushes
    file_a.write_text("clone A edit\n", encoding="utf-8")
    _git(clone_a, "commit", "-am", "commit from A")
    _git(clone_a, "push", "origin", "main")

    # Clone B makes a conflicting commit locally
    file_b = clone_b / "file.txt"
    file_b.write_text("clone B conflicting edit\n", encoding="utf-8")
    _git(clone_b, "commit", "-am", "commit from B")

    # Clone B fetches and discovers divergence
    _git(clone_b, "fetch", "origin", "main")

    # Quarantine diverged commits in Clone B
    ok, q_branch, msg = quarantine_diverged_commits(clone_b, remote="origin", branch="main")
    assert ok is True
    assert q_branch.startswith("quarantine/diverged-")

    # Clone B's main is now clean and aligned with origin/main (has clone A edit)
    assert file_b.read_text(encoding="utf-8") == "clone A edit\n"

    # Quarantine branch holds the clone B edit
    q_branches = list_quarantine_branches(clone_b)
    assert len(q_branches) == 1
    assert q_branch in q_branches[0]


def test_publish_changes_handles_conflict_via_quarantine(tmp_path: Path) -> None:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)

    clone_a = tmp_path / "clone_a"
    subprocess.run(["git", "clone", str(remote), str(clone_a)], check=True)
    f_a = clone_a / "03-INFRA" / "conf.yaml"
    f_a.parent.mkdir(parents=True)
    f_a.write_text("key: value_base\n", encoding="utf-8")
    _git(clone_a, "add", "-A")
    _git(clone_a, "commit", "-m", "base")
    _git(clone_a, "push", "origin", "main")

    clone_b = tmp_path / "clone_b"
    subprocess.run(["git", "clone", str(remote), str(clone_b)], check=True)

    # Clone A pushes an update
    f_a.write_text("key: value_a\n", encoding="utf-8")
    _git(clone_a, "commit", "-am", "edit from A")
    _git(clone_a, "push", "origin", "main")

    # Clone B makes a conflicting change
    f_b = clone_b / "03-INFRA" / "conf.yaml"
    f_b.write_text("key: value_b\n", encoding="utf-8")
    _git(clone_b, "commit", "-am", "edit from B")

    # Publish in Clone B: should rebase, conflict, abort, quarantine, and reset cleanly
    success, msg = publish_changes(clone_b, branch="main", remote="origin")
    # Preserved, but not published: a caller must not read this as success.
    assert success is False
    assert "quarantine" in msg.lower()

    # Clone B's main has origin/main content
    assert f_b.read_text(encoding="utf-8") == "key: value_a\n"

    # Quarantine branch exists
    q_branches = list_quarantine_branches(clone_b)
    assert len(q_branches) == 1


def test_quarantine_refuses_with_uncommitted_tracked_changes(tmp_path: Path) -> None:
    """Divergence plus uncommitted tracked changes: the quarantine refuses
    before creating anything, and the in-progress work stays in the tree
    (Invariant 1: a dirty working tree is never touched)."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)

    clone_a = tmp_path / "clone_a"
    subprocess.run(["git", "clone", str(remote), str(clone_a)], check=True)
    f_a = clone_a / "03-INFRA" / "conf.yaml"
    f_a.parent.mkdir(parents=True)
    note_a = clone_a / "04-NOW" / "nota.md"
    note_a.parent.mkdir(parents=True)
    f_a.write_text("key: value_base\n", encoding="utf-8")
    note_a.write_text("appunti base\n", encoding="utf-8")
    _git(clone_a, "add", "-A")
    _git(clone_a, "commit", "-m", "base")
    _git(clone_a, "push", "origin", "main")

    clone_b = tmp_path / "clone_b"
    subprocess.run(["git", "clone", str(remote), str(clone_b)], check=True)
    _git(clone_b, "config", "user.email", "test@example.com")
    _git(clone_b, "config", "user.name", "Test")

    # Clone A pushes an update
    f_a.write_text("key: value_a\n", encoding="utf-8")
    _git(clone_a, "commit", "-am", "edit from A")
    _git(clone_a, "push", "origin", "main")

    # Clone B makes a conflicting commit, then edits a TRACKED note without committing
    f_b = clone_b / "03-INFRA" / "conf.yaml"
    f_b.write_text("key: value_b\n", encoding="utf-8")
    _git(clone_b, "commit", "-am", "edit from B")
    note_b = clone_b / "04-NOW" / "nota.md"
    note_b.write_text("appunti IMPORTANTI non committati\n", encoding="utf-8")
    head_before = _git(clone_b, "rev-parse", "HEAD").stdout.strip()

    ok, q_branch, msg = quarantine_diverged_commits(clone_b, remote="origin", branch="main")

    assert ok is False
    assert q_branch == "" and "uncommitted" in msg.lower(), msg
    # The in-progress edit is still there, untouched.
    assert note_b.read_text(encoding="utf-8") == "appunti IMPORTANTI non committati\n"
    # The committed diverging edit is still there too: nothing was reset.
    assert f_b.read_text(encoding="utf-8") == "key: value_b\n"
    # And nothing was created or moved.
    assert list_quarantine_branches(clone_b) == []
    assert _git(clone_b, "rev-parse", "HEAD").stdout.strip() == head_before


def test_doctor_reports_quarantine_branch(tmp_path: Path) -> None:
    repo = tmp_path / "vault"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    f = repo / "README.md"
    f.write_text("# Vault\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init")

    # No quarantine branch initially
    outcome = check_quarantine_branches(repo)
    assert outcome.severity == Severity.OK

    # Create a quarantine branch
    _git(repo, "branch", "quarantine/diverged-20260822-120000")
    outcome = check_quarantine_branches(repo)
    assert outcome.severity == Severity.WARN
    assert "quarantine/diverged-20260822-120000" in outcome.message
    assert outcome.action is not None

    # Delete quarantine branch -> OK
    _git(repo, "branch", "-D", "quarantine/diverged-20260822-120000")
    outcome_after = check_quarantine_branches(repo)
    assert outcome_after.severity == Severity.OK


def test_quarantine_keeps_the_branch_when_the_reset_fails(tmp_path: Path, monkeypatch) -> None:
    """A failed hard reset after the branch was created must report it and
    leave the diverged commits reachable on the quarantine branch: nothing
    that was saved may disappear with the failure."""
    import nexgen_core.git_ops as git_ops

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True)
    _git(clone, "config", "user.email", "test@example.com")
    _git(clone, "config", "user.name", "Test")
    (clone / "f.txt").write_text("base\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-m", "base")
    _git(clone, "push", "origin", "main")

    real_run_git = git_ops.run_git

    def failing_reset(repo_dir, *args, **kwargs):
        if tuple(args[:2]) == ("reset", "--hard"):
            return subprocess.CompletedProcess(args, 1, "", "fatal: synthetic reset failure")
        return real_run_git(repo_dir, *args, **kwargs)

    monkeypatch.setattr(git_ops_run, "run_git", failing_reset)
    _git(clone, "fetch", "origin", "main")
    (clone / "f.txt").write_text("local work\n", encoding="utf-8")
    _git(clone, "commit", "-am", "local diverging work")
    local_head = _git(clone, "rev-parse", "HEAD").stdout.strip()

    ok, q_branch, msg = git_ops.quarantine_diverged_commits(clone, remote="origin", branch="main")

    assert ok is False and "reset" in msg.lower()
    assert q_branch.startswith("quarantine/diverged-")
    # The work is still reachable: the branch holds the diverged commit.
    assert _git(clone, "rev-parse", q_branch).stdout.strip() == local_head


def test_quarantine_refuses_wrong_head_branch(tmp_path: Path) -> None:
    """Quarantine realigns `branch`: running it while HEAD is elsewhere
    must refuse instead of resetting a branch nobody named."""
    import nexgen_core.git_ops as git_ops

    repo = tmp_path / "vault"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "f.txt").write_text("x\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init")
    _git(repo, "checkout", "-b", "feature")
    ok, q_branch, _msg = git_ops.quarantine_diverged_commits(repo, remote="origin", branch="main")
    assert ok is False
    assert q_branch == ""


def test_is_infra_file_ignores_substring_traps() -> None:
    from nexgen_core.git_ops import is_infra_file

    assert is_infra_file("03-INFRA/mcp/manifest.yaml") is True
    assert is_infra_file("03-INFRA/agent-universal-layer/skills/x/SKILL.md") is True
    assert is_infra_file("vault/AGENTS.md") is True
    assert is_infra_file("docs/mcp/note.md") is False
    assert is_infra_file("backup/AGENTS.md.bak") is False
    assert is_infra_file("notes/03-INFRA/draft.md") is False
    assert is_infra_file("04-NOW/nota.md") is False


def test_uncommitted_files_survive_rename_spaces_unicode(tmp_path: Path) -> None:
    repo = tmp_path / "vault"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "plain.txt").write_text("a", encoding="utf-8")
    (repo / "sp ace.txt").write_text("b", encoding="utf-8")
    (repo / "unicodè.txt").write_text("c", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init")
    (repo / "plain.txt").write_text("a2", encoding="utf-8")
    (repo / "sp ace.txt").write_text("b2", encoding="utf-8")
    _git(repo, "mv", "unicodè.txt", "renamed.txt")
    (repo / "renamed.txt").write_text("c2", encoding="utf-8")

    dirty = get_uncommitted_files(repo)
    assert "plain.txt" in dirty
    assert "sp ace.txt" in dirty
    assert "renamed.txt" in dirty
    assert not any("->" in entry for entry in dirty)
    assert _git(repo, "add", "--", *dirty).returncode == 0


def test_mirror_failure_is_reported_not_silent(tmp_path: Path) -> None:
    """A dead mirror must appear in the message, and the primary must never
    be pushed twice when listed among mirrors."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True)
    _git(clone, "config", "user.email", "test@example.com")
    _git(clone, "config", "user.name", "Test")
    (clone / "f.txt").write_text("base\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-m", "base")
    _git(clone, "push", "origin", "main")
    (clone / "f.txt").write_text("x\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-m", "work")

    from nexgen_core.git_ops import publish_changes
    from nexgen_core.i18n import set_language

    set_language("en")
    try:
        ok, msg = publish_changes(
            clone, branch="main", remote="origin",
            mirrors=["origin", "file:///nonexistent-mirror.git"],
            commit_msg="sync",
        )
    finally:
        set_language(None)
    assert ok is True
    assert "Published successfully" in msg
    assert "nonexistent-mirror" in msg


def test_untracked_infra_files_are_listed_not_committed(tmp_path: Path) -> None:
    from nexgen_core.git_ops import get_untracked_infra_files

    repo = tmp_path / "vault"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("# v\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init")
    infra = repo / "03-INFRA" / "new-skill.yaml"
    infra.parent.mkdir(parents=True)
    infra.write_text("x: 1\n", encoding="utf-8")
    (repo / "scratch.md").write_text("tmp\n", encoding="utf-8")

    found = get_untracked_infra_files(repo)
    assert "03-INFRA/new-skill.yaml" in found
    assert "scratch.md" not in found


def test_quarantine_refuses_when_git_status_cannot_answer(tmp_path: Path, monkeypatch) -> None:
    """MUST-19: se `git status` fallisce, "non ho potuto guardare" non e'
    "pulito". La quarantena deve fermarsi, non azzerare il lavoro con un
    reset --hard letto da una risposta vuota."""
    import nexgen_core.git_ops as git_ops

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True)
    _git(clone, "config", "user.email", "test@example.com")
    _git(clone, "config", "user.name", "Test")
    (clone / "f.txt").write_text("base\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-m", "base")
    _git(clone, "push", "origin", "main")

    real_run_git = git_ops.run_git

    def failing_status(repo_dir, *args, **kwargs):
        if args and args[0] == "status":
            return subprocess.CompletedProcess(args, 128, "", "fatal: unable to read tree")
        return real_run_git(repo_dir, *args, **kwargs)

    monkeypatch.setattr(git_ops_run, "run_git", failing_status)
    _git(clone, "fetch", "origin", "main")
    (clone / "f.txt").write_text("local work\n", encoding="utf-8")
    _git(clone, "commit", "-am", "local diverging work")
    local_head = _git(clone, "rev-parse", "HEAD").stdout.strip()

    ok, q_branch, msg = git_ops.quarantine_diverged_commits(clone, remote="origin", branch="main")

    assert ok is False and q_branch == ""
    assert "unreadable" in msg
    assert _git(clone, "rev-parse", "HEAD").stdout.strip() == local_head, "HEAD non si e' mosso"
    assert not _git(clone, "branch", "--list", "quarantine/*").stdout.strip(), "nulla e' stato spostato"


def test_quarantine_decides_on_one_status_read(tmp_path: Path, monkeypatch) -> None:
    """MUST-19, ritocco a lettura singola: la decisione "sporco/pulito" esce
    dalla status che la quarantena ha gia' letto. Una seconda lettura puo'
    fallire e rispondere "pulito" sopra l'albero sporco visto dalla prima:
    il reset --hard passerebbe sopra modifiche non committate."""
    import nexgen_core.git_ops as git_ops

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", str(remote), str(clone)], check=True)
    _git(clone, "config", "user.email", "test@example.com")
    _git(clone, "config", "user.name", "Test")
    (clone / "f.txt").write_text("base\n", encoding="utf-8")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-m", "base")
    _git(clone, "push", "origin", "main")
    _git(clone, "fetch", "origin", "main")
    (clone / "f.txt").write_text("local work\n", encoding="utf-8")
    _git(clone, "commit", "-am", "local diverging work")
    (clone / "f.txt").write_text("uncommitted local edit\n", encoding="utf-8")
    head_before = _git(clone, "rev-parse", "HEAD").stdout.strip()

    real_run_git = git_ops.run_git
    status_reads: list[int] = []

    def one_status_read(repo_dir, *args, **kwargs):
        if args and args[0] == "status":
            status_reads.append(1)
            if len(status_reads) > 1:
                return subprocess.CompletedProcess(args, 128, "", "fatal: .git/index.lock: unable to read tree")
        return real_run_git(repo_dir, *args, **kwargs)

    monkeypatch.setattr(git_ops_run, "run_git", one_status_read)

    ok, q_branch, msg = git_ops.quarantine_diverged_commits(clone, remote="origin", branch="main")

    assert ok is False and q_branch == "", msg
    assert "uncommitted" in msg.lower(), msg
    assert (clone / "f.txt").read_text(encoding="utf-8") == "uncommitted local edit\n"
    assert _git(clone, "rev-parse", "HEAD").stdout.strip() == head_before, "HEAD non si e' mosso"
    assert not _git(clone, "branch", "--list", "quarantine/*").stdout.strip(), "nulla e' stato spostato"
    assert len(status_reads) == 1, "una sola lettura decide: la seconda puo' fallire e mentire"


def test_the_quarantine_helpers_are_the_ones_git_ops_exports() -> None:
    from nexgen_core import git_ops, git_ops_quarantine

    assert git_ops.quarantine_diverged_commits is git_ops_quarantine.quarantine_diverged_commits
    assert git_ops.list_quarantine_branches is git_ops_quarantine.list_quarantine_branches
    assert git_ops_quarantine.quarantine_diverged_commits("/nonexistent", remote="-evil")[:2] == (False, "")


@pytest.mark.parametrize("road", ["the guard", "a publication", "one named note"])
def test_saved_work_stays_in_the_folder_on_a_machine_without_a_git_identity(tmp_path, monkeypatch, road):
    """The setup and the notes left the folder at the first new release: git only wanted a name to put on them."""
    from types import SimpleNamespace

    from nexgen_core.guard_git import converge_git_phase
    from nexgen_core.guard_result import GuardMode

    origin, vault = tmp_path / "origin", tmp_path / "casa mia è" / "vault"
    subprocess.run(["git", "init", "-q", "-b", "main", str(origin)], check=True, capture_output=True, timeout=60)
    profile = "03-INFRA/profile.yaml"
    (origin / "03-INFRA").mkdir()
    (origin / profile).write_bytes(b"one\n")
    _git(origin, "add", "-A")
    _git(origin, "commit", "-qm", "old")
    subprocess.run(["git", "clone", "-q", str(origin), str(vault)], check=True, capture_output=True, timeout=60)
    note = "nota di lunedì.md"
    (vault / note).write_bytes("però\r\n".encode())
    _git(vault, "add", "-A")
    _git(vault, "commit", "-qm", "a note")
    (vault / profile).write_bytes(b"mine\n")  # a setting changed and not yet saved
    (origin / "new").write_bytes(b"new\n")
    _git(origin, "add", "-A")
    _git(origin, "commit", "-qm", "new")
    _git(origin, "checkout", "-q", "-b", "elsewhere")  # so that main can be published to

    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    _git(vault, "config", "user.useConfigOnly", "true")
    config = (vault / ".git" / "config").read_bytes()

    if road == "the guard":
        runner = SimpleNamespace(vault_data=vault, home=tmp_path, engine_root=vault / "03-INFRA")
        stopped = converge_git_phase(runner, GuardMode.APPLY, False, "origin", "main", [])
        assert stopped is None, stopped.message
    else:
        (vault / "seconda nota.md").write_bytes(b"two\n")
        if road == "one named note":
            _git(vault, "reset", "-q", "--soft", "HEAD~1")  # only the named notes are on their way
        named = [note, "seconda nota.md"] if road == "one named note" else None
        ok, message = publish_changes(vault, commit_msg="notes", files_to_commit=named)
        assert ok, message
        assert (vault / "seconda nota.md").read_bytes() == b"two\n"

    assert (vault / note).read_bytes() == "però\r\n".encode()
    assert (vault / profile).read_bytes() == b"mine\n"
    assert (vault / "new").read_bytes() == b"new\n"
    assert list_quarantine_branches(vault) == []
    assert (vault / ".git" / "config").read_bytes() == config
