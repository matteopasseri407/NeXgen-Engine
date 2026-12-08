"""Another computer pushes to the Vault between our fetch and our push.

The repositories are real ones under the test's directory. The "other computer" is a second
clone that pushes just before our own `git push` reaches the remote.
"""
from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from nexgen_core import git_ops_run, updater_pin
from nexgen_core.git_ops import publish_changes
from nexgen_core.processes import no_window_kwargs


def git(repo, *args) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, encoding="utf-8", capture_output=True, check=True,
                          **no_window_kwargs()).stdout


def settle(repo, hooks) -> None:
    for key, value in (("user.name", "Test"), ("user.email", "test@example.com"), ("commit.gpgsign", "false"),
                       ("core.hooksPath", str(hooks))):
        git(repo, "config", key, value)


class World:
    def __init__(self, tmp_path, monkeypatch) -> None:
        self.remote, self.repo, self.peer = tmp_path / "remote.git", tmp_path / "repo", tmp_path / "peer"
        git(tmp_path, "init", "-q", "--bare", "--initial-branch=main", str(self.remote))
        git(tmp_path, "clone", "-q", str(self.remote), str(self.repo))
        settle(self.repo, tmp_path / "no-hooks")
        git(self.repo, "checkout", "-q", "-B", "main")
        (self.repo / "pin.txt").write_text("old\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "baseline")
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(tmp_path, "clone", "-q", str(self.remote), str(self.peer))
        settle(self.peer, tmp_path / "no-hooks")
        self.pushes = 0
        self.races: list[str] = []  # the files the peer writes, one push of ours at a time
        real = git_ops_run.run_git

        def run_git(repo, *args, **kwargs):
            if args[0] == "push" and repo == self.repo:
                self.pushes += 1
                if self.races:
                    self.peer_pushes(self.races.pop(0))
            return real(repo, *args, **kwargs)

        monkeypatch.setattr(git_ops_run, "run_git", run_git)

    def peer_pushes(self, name: str) -> None:
        git(self.peer, "pull", "-q", "origin", "main")
        (self.peer / name).write_text(f"from the peer, push {self.pushes}\n", encoding="utf-8")
        git(self.peer, "add", name)
        git(self.peer, "commit", "-q", "-m", f"peer writes {name}")
        git(self.peer, "push", "-q", "origin", "main")

    def publish_pin(self):
        (self.repo / "pin.txt").write_text("new\n", encoding="utf-8")
        return publish_changes(self.repo, commit_msg="pin", files_to_commit=["pin.txt"])

    def on_remote(self, path: str) -> str:
        return git(self.remote, "show", f"main:{path}")


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_a_named_file_is_rebased_alone_and_sent_after_two_races(world):
    world.races = ["first.md", "second.md"]

    ok, said = world.publish_pin()

    assert ok, said
    assert world.pushes == 3 and world.on_remote("pin.txt") == "new\n"
    assert world.on_remote("first.md") and world.on_remote("second.md")


def test_a_plain_push_tries_again_too(world):
    world.races = ["first.md", "second.md"]
    (world.repo / "mine.md").write_text("mine\n", encoding="utf-8")
    git(world.repo, "add", "mine.md")
    git(world.repo, "commit", "-q", "-m", "mine")

    ok, said = publish_changes(world.repo)

    assert ok, said
    assert world.on_remote("mine.md") == "mine\n" and world.on_remote("second.md")


def test_a_remote_that_keeps_advancing_stops_after_three_more_tries(world):
    world.races = [f"note-{n}.md" for n in range(9)]

    ok, _ = world.publish_pin()

    assert not ok and world.pushes == 4 and world.on_remote("pin.txt") == "old\n"


def test_a_real_conflict_on_the_same_file_stops_and_names_it(world):
    world.races = ["pin.txt"]

    ok, said = world.publish_pin()

    assert not ok and "pin.txt" in said and world.pushes == 1
    assert git(world.repo, "log", "-1", "--format=%s").strip() == "pin"
    assert git(world.repo, "status", "--porcelain", "--untracked-files=no") == ""
    assert not (world.repo / ".git" / "rebase-merge").exists()


def test_a_copy_behind_with_pending_work_replays_only_the_named_file(world):
    for name in ("one.md", "two.md", "three.md"):
        world.peer_pushes(name)
    for name, text in (("staged.md", "staged by another writer\n"), ("loose.md", "not staged\n")):
        (world.repo / name).write_text(text, encoding="utf-8")
    git(world.repo, "add", "staged.md")

    ok, said = world.publish_pin()

    assert ok, said
    assert world.on_remote("pin.txt") == "new\n" and world.on_remote("three.md")
    assert git(world.repo, "status", "--porcelain").splitlines() == ["A  staged.md", "?? loose.md"]
    assert (world.repo / "loose.md").read_text(encoding="utf-8") == "not staged\n"
    assert len(git(world.repo, "worktree", "list").splitlines()) == 1


def test_a_commit_left_local_is_sent_by_the_next_try(world):
    (world.repo / "pin.txt").write_text("new\n", encoding="utf-8")
    git(world.repo, "commit", "-q", "-am", "pin")
    world.peer_pushes("one.md")

    ok, said = world.publish_pin()

    assert ok, said
    assert world.on_remote("pin.txt") == "new\n" and world.on_remote("one.md")


def test_pending_work_on_a_file_the_remote_changed_is_not_overwritten(world):
    world.peer_pushes("shared.md")
    (world.repo / "shared.md").write_text("mine, not committed\n", encoding="utf-8")

    ok, said = world.publish_pin()

    assert not ok and "shared.md" in said
    assert (world.repo / "shared.md").read_text(encoding="utf-8") == "mine, not committed\n"
    assert git(world.repo, "log", "-1", "--format=%s").strip() == "pin"


def test_a_refusal_that_is_not_a_race_is_not_tried_again(world, monkeypatch):
    real = git_ops_run.run_git
    refused = []

    def run_git(repo, *args, **kwargs):
        if args[0] == "push":
            refused.append(args)
            return SimpleNamespace(returncode=1, stdout="", stderr="permission denied")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(git_ops_run, "run_git", run_git)

    ok, said = world.publish_pin()

    assert not ok and "permission denied" in said and len(refused) == 1


def test_a_pin_given_up_after_the_retries_leaves_no_commit_behind(world):
    world.races = [f"note-{n}.md" for n in range(9)]

    def run(command, **kwargs):
        ok, said = publish_changes(world.repo, commit_msg="pin", files_to_commit=["pin.txt"])
        return SimpleNamespace(returncode=0 if ok else 1, stdout=said, stderr="")

    updater = SimpleNamespace(_run=run, _assert_clean=lambda *a, **k: None)

    with pytest.raises(updater_pin.PinNotPublished):
        updater_pin.commit_split_pin(updater, pin_file=world.repo / "pin.txt", target_head="new", target="v9",
                                     data_repo=world.repo, entry=["nexgen"])

    assert (world.repo / "pin.txt").read_text(encoding="utf-8") == "old\n"
    assert git(world.repo, "status", "--porcelain", "--untracked-files=no") == ""
    assert git(world.repo, "rev-list", "--count", "origin/main..HEAD").strip() == "0"
