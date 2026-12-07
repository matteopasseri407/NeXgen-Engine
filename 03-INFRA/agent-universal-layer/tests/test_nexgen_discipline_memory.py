"""The gate remembers a green proof, never a refusal, and asks again whenever in doubt."""
import json
import os
import subprocess
from pathlib import Path

import pytest
from nexgen_core.discipline import memory, regress
from nexgen_core.discipline.config import Config
from nexgen_core.discipline.regress import check_commits

CFG = Config(review_paths=("src/*",))
BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
REAL_TEST = "from src.calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
TAUTOLOGY = "from src.calc import add\n\n\ndef test_add():\n    assert add(2, 3) == add(2, 3)\n"


def start(repo):
    repo.write("src/__init__.py", "")
    repo.write("src/calc.py", BUGGY)
    base = repo.commit("add calc")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.git("checkout", "-q", "-b", "developer")
    return base


def one_fix(repo, test=REAL_TEST):
    base = start(repo)
    repo.write("src/calc.py", FIXED)
    repo.write("tests/test_calc.py", test)
    repo.commit("fix: add subtracted instead of adding")
    return base


def problems(repo, base):
    return [str(v) for v in check_commits(repo.path, CFG, base, "HEAD")]


@pytest.fixture
def runs(monkeypatch):
    """Stand in for the test runs: green after, red before; `runs.before` changes the second answer."""

    class Runs(list):
        before = (1, "1 failed in 0.01s")

    seen = Runs()

    def fake(root, rev, tests, command, new_tests_from):
        seen.append(rev)
        code, out = seen.before if rev.endswith("^") else (0, "1 passed in 0.01s")
        return subprocess.CompletedProcess([], code, out, "")

    monkeypatch.setattr(regress, "_run", fake)
    return seen


def test_a_commit_proven_green_is_not_run_again(repo, runs):
    base = one_fix(repo)
    assert problems(repo, base) == []
    assert len(runs) == 2
    assert problems(repo, base) == []
    assert len(runs) == 2


def test_the_memory_is_kept_outside_the_repository(repo, runs):
    base = one_fix(repo)
    problems(repo, base)
    folder = Path(os.environ["NEXGEN_GATE_MEMORY_DIR"])
    assert list(folder.glob("*.json"))
    assert repo.path not in folder.parents
    assert repo.git("status", "--porcelain") == ""


def test_the_default_memory_is_in_the_users_state_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("NEXGEN_GATE_MEMORY_DIR")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    assert memory._folder() == tmp_path / "state" / "nexgen-gate-memory"


def test_a_refusal_is_never_remembered(repo, runs):
    runs.before = (0, "1 passed in 0.01s")
    base = one_fix(repo)
    first, second = problems(repo, base), problems(repo, base)
    assert first == second
    assert "prove nothing" in first[0]
    assert len(runs) == 4


def test_changing_the_gate_rules_forgets_every_verdict(repo, runs, monkeypatch, tmp_path_factory):
    rules = tmp_path_factory.mktemp("rules")
    (rules / "regress.py").write_text("RULE = 1\n", encoding="utf-8")
    monkeypatch.setattr(memory, "PACKAGE", rules)
    base = one_fix(repo)
    problems(repo, base)
    (rules / "regress.py").write_text("RULE = 2\n", encoding="utf-8")
    problems(repo, base)
    assert len(runs) == 4


def test_a_changed_test_environment_is_judged_again(repo, runs, monkeypatch):
    base = one_fix(repo)
    problems(repo, base)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-p no:randomly")
    problems(repo, base)
    assert len(runs) == 4


def test_the_same_tree_on_another_parent_is_judged_again(repo, runs):
    base = one_fix(repo)
    problems(repo, base)
    tree = repo.git("rev-parse", "HEAD^{tree}")
    repo.git("checkout", "-q", "-b", "side", base)
    repo.write("docs/notes.md", "another parent\n")
    other = repo.commit("notes")
    moved = repo.git("commit-tree", tree, "-p", other, "-m", "fix: add subtracted instead of adding")
    check_commits(repo.path, CFG, base, moved)
    assert len(runs) == 4


@pytest.mark.parametrize("damage", [
    lambda text: "not json",
    lambda text: json.dumps({**json.loads(text), "verdict": "red"}),
    lambda text: json.dumps({**json.loads(text), "saved": 0}),
    lambda text: json.dumps({**json.loads(text), "key": {}}),
])
def test_an_entry_in_doubt_is_judged_again(repo, runs, damage):
    base = one_fix(repo)
    problems(repo, base)
    [entry] = Path(os.environ["NEXGEN_GATE_MEMORY_DIR"]).glob("*.json")
    entry.write_text(damage(entry.read_text(encoding="utf-8")), encoding="utf-8")
    problems(repo, base)
    assert len(runs) == 4


@pytest.mark.parametrize("before", [(2, "KeyboardInterrupt"), (-9, ""), (3, "INTERNALERROR")])
def test_a_run_that_broke_instead_of_failing_is_not_remembered(repo, runs, before):
    """Refused, and asked again at the next push: after, before, and before once more, each time."""
    runs.before = before
    base = one_fix(repo)
    assert "was closed" in problems(repo, base)[0]
    assert "was closed" in problems(repo, base)[0]
    assert len(runs) == 6


def test_a_command_the_engine_cannot_see_into_is_not_remembered(repo, runs):
    base = one_fix(repo)
    cfg = Config(review_paths=("src/*",), test_command="npm test")
    check_commits(repo.path, cfg, base, "HEAD")
    check_commits(repo.path, cfg, base, "HEAD")
    assert len(runs) == 4


def test_the_memory_can_be_turned_off(repo, runs, monkeypatch):
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    base = one_fix(repo)
    problems(repo, base)
    problems(repo, base)
    assert len(runs) == 4


def test_the_same_queue_gets_the_same_verdict_with_and_without_memory(repo, monkeypatch):
    """Real test runs over a queue holding every kind of refusal beside a good fix."""
    start(repo)
    repo.write("src/other.py", "X = 0\n")
    base = repo.commit("add other")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.write("src/calc.py", FIXED)
    repo.write("tests/test_calc.py", REAL_TEST)
    repo.commit("fix: a good one")
    repo.write("src/other.py", "X = 1\n")
    repo.write("tests/test_other.py", "from src.other import X\n\n\ndef test_x():\n    assert X == X\n")
    repo.commit("fix: a test that proves nothing")
    repo.write("src/other.py", "X = 2\n")
    repo.commit("fix: no test at all")
    repo.write("src/other.py", "X = 3\n")
    repo.commit("critical code without a test")
    repo.write("src/other.py", "X = 4\n")
    repo.write("tests/test_never.py", "def test_never():\n    assert False\n")
    repo.commit("fix: a test that never passes")

    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    without = problems(repo, base)
    monkeypatch.delenv("NEXGEN_GATE_MEMORY")
    cold, warm = problems(repo, base), problems(repo, base)

    def shape(found):  # a failing run's tail names temporary folders and durations
        return [line.split("(exit")[0] for line in found]

    assert len(without) == 4
    assert shape(without) == shape(cold) == shape(warm)
    assert len(list(Path(os.environ["NEXGEN_GATE_MEMORY_DIR"]).glob("*.json"))) == 1
