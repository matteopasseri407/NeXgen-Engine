"""The gate judges a few commits at a time, says where it is, and refuses what it refused one at a time."""
import subprocess
import threading

import pytest
from nexgen_core.discipline import regress
from nexgen_core.discipline.config import Config
from nexgen_core.discipline.regress import check_commits

CFG = Config(review_paths=("src/*",))


def queue(repo, count):
    """`count` fix commits on top of what the remote has; returns the base."""
    for i in range(count):
        repo.write(f"src/part{i}.py", "X = 0\n")
    base = repo.commit("add parts")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    for i in range(count):
        repo.write(f"src/part{i}.py", "X = 1\n")
        repo.write(f"tests/test_part{i}.py", f"def test_part():\n    assert {i} >= 0\n")
        repo.commit(f"fix: part {i}")
    return base


class Runs:
    """Stand in for the test runs, counting how many are going at once."""

    def __init__(self, together: int = 1):
        self.lock = threading.Lock()
        self.now = self.most = 0
        self.together = threading.Barrier(together)
        self.tautologies: tuple[str, ...] = ()

    def __call__(self, root, rev, tests, command, new_tests_from):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        try:
            self.together.wait(timeout=60)
            passes = not rev.endswith("^") or tests[0] in self.tautologies
            return subprocess.CompletedProcess([], 0 if passes else 1, "1 passed in 0.01s" if passes else "1 failed in 0.01s", "")
        finally:
            with self.lock:
                self.now -= 1


@pytest.mark.parametrize("setting, jobs", [(None, 2), ("3", 3), ("1", 1), ("0", 1), ("many", 2)])
def test_proofs_run_together_up_to_the_cap(repo, monkeypatch, setting, jobs):
    if setting is not None:
        monkeypatch.setenv("NEXGEN_GATE_JOBS", setting)
    runs = Runs(together=jobs)  # a run waits until `jobs` of them are going, so fewer would fail
    monkeypatch.setattr(regress, "_run", runs)
    assert check_commits(repo.path, CFG, queue(repo, 6), "HEAD") == []
    assert runs.most == jobs


def test_refusals_are_the_same_and_in_commit_order_whatever_the_number_of_jobs(repo, monkeypatch):
    runs = Runs()
    runs.tautologies = ("tests/test_part1.py", "tests/test_part4.py")
    monkeypatch.setattr(regress, "_run", runs)
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    base = queue(repo, 6)
    monkeypatch.setenv("NEXGEN_GATE_JOBS", "1")
    alone = [str(v) for v in check_commits(repo.path, CFG, base, "HEAD")]
    monkeypatch.setenv("NEXGEN_GATE_JOBS", "4")
    together = [str(v) for v in check_commits(repo.path, CFG, base, "HEAD")]
    assert together == alone
    assert [("part 1" in alone[0]), ("part 4" in alone[1])] == [True, True]


def test_each_commit_reports_a_line_with_what_is_left(repo, monkeypatch, capsys):
    monkeypatch.setattr(regress, "_run", Runs())
    check_commits(repo.path, CFG, queue(repo, 3), "HEAD")
    said = capsys.readouterr()
    assert said.out == ""
    for line in ("judging 3 commit(s), up to 2 at a time", "running its tests", "1/3 ", "2 left", "3/3 ", "0 left"):
        assert line in said.err
    assert said.err.count(" ok (fix: part ") == 3
    check_commits(repo.path, CFG, repo.git("rev-parse", "HEAD~3"), "HEAD")
    assert capsys.readouterr().err.count("already proven green") == 3


def test_real_test_runs_in_parallel_leave_no_worktree_behind(repo):
    """Real git worktrees and real pytest, two commits at a time."""
    repo.write("src/__init__.py", "")
    repo.write("src/a.py", "X = 0\n")
    repo.write("src/b.py", "X = 0\n")
    base = repo.commit("add parts")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    for name in ("a", "b"):
        repo.write(f"src/{name}.py", "X = 1\n")
        repo.write(f"tests/test_{name}.py", f"from src.{name} import X\n\n\ndef test_x():\n    assert X == 1\n")
        repo.commit(f"fix: {name}")
    assert check_commits(repo.path, CFG, base, "HEAD") == []
    assert len(repo.git("worktree", "list").splitlines()) == 1
