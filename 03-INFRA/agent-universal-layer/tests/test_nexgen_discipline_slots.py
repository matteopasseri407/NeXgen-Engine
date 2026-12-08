"""The gate waits for a seat before a proof run's time limit starts, and always gives it back.

Every seat folder is under the test's own temporary directory. Where a run is replaced, only
the pytest command is: git still runs for real.
"""
import subprocess
import threading

import pytest
from nexgen_core import heavy_slots
from nexgen_core.discipline import regress
from nexgen_core.discipline.config import Config
from nexgen_core.discipline.regress import check_commits

CFG = Config(review_paths=("src/*",))
REAL_RUN = subprocess.run
PYTEST = "python -m pytest -q"


@pytest.fixture
def seats(tmp_path, monkeypatch):
    """One seat on a pretend computer, in a process that holds none."""
    for name in ("CI", heavy_slots.HELD_VAR, "PYTEST_ADDOPTS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv(heavy_slots.SLOTS_VAR, "1")
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    return heavy_slots.slot_dir()


def take(directory):
    """A free seat taken right now, or None: what any other run on this computer would find."""
    return heavy_slots.take_slot(directory, lambda line: None, {heavy_slots.SLOTS_VAR: "1"}, max_wait=0)


def fix(repo, test="def test_part():\n    from src.part import X\n    assert X == 1\n"):
    repo.write("src/part.py", "X = 0\n")
    base = repo.commit("add part")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.write("src/part.py", "X = 1\n")
    repo.write("tests/test_part.py", test)
    return base, repo.commit("fix: part")


def replace_pytest(monkeypatch, runner):
    def run(argv, **kwargs):
        if isinstance(argv, list) and argv[1:3] == ["-m", "pytest"]:
            return runner(argv, kwargs)
        return REAL_RUN(argv, **kwargs)

    monkeypatch.setattr(regress.subprocess, "run", run)


def passed(argv):
    return subprocess.CompletedProcess(argv, 0, "1 passed in 0.01s", "")


def test_the_wait_for_a_seat_is_over_before_the_time_limit_starts(repo, seats, monkeypatch):
    _base, commit = fix(repo)
    other = take(seats)
    events = []

    def say(line):
        events.append("waiting" if "waiting for a test slot" in line else line)
        other.release()  # the other run ends while the gate is waiting

    def runner(argv, kwargs):
        events.append(("started", kwargs["timeout"], kwargs["env"].get(heavy_slots.HELD_VAR), take(seats)))
        return passed(argv)

    monkeypatch.setattr(regress, "_say", say)
    replace_pytest(monkeypatch, runner)

    regress._run(repo.path, commit, ["tests/test_part.py"], PYTEST, commit)

    # Nothing ran while it waited; then the run got the whole limit, its seat taken and marked for the child.
    assert events == ["waiting", ("started", 600, "1", None)]


def test_the_child_takes_no_second_seat_and_the_gates_own_environment_is_not_marked(repo, seats, monkeypatch):
    import os

    _base, commit = fix(repo)
    seen = []

    def runner(argv, kwargs):
        child = dict(kwargs["env"])
        seen.append(heavy_slots.take_slot(seats, seen.append, child, max_wait=0))  # what the child's conftest does
        seen.append(os.environ.get(heavy_slots.HELD_VAR))
        return passed(argv)

    replace_pytest(monkeypatch, runner)

    regress._run(repo.path, commit, ["tests/test_part.py"], PYTEST, commit)

    assert seen == [None, None]


def test_two_commits_judged_together_hold_a_seat_each(repo, seats, monkeypatch):
    monkeypatch.setenv(heavy_slots.SLOTS_VAR, "2")
    for i in range(2):
        repo.write(f"src/part{i}.py", "X = 0\n")
    base = repo.commit("add parts")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    for i in range(2):
        repo.write(f"src/part{i}.py", "X = 1\n")
        repo.write(f"tests/test_part{i}.py", "def test_part():\n    assert True\n")
        repo.commit(f"fix: part {i}")
    together, busy = threading.Barrier(2), []

    def runner(argv, kwargs):
        together.wait(timeout=60)
        free = heavy_slots.take_slot(seats, lambda line: None, {heavy_slots.SLOTS_VAR: "2"}, max_wait=0)
        busy.append(free is None)
        together.wait(timeout=60)
        if free:
            free.release()
        code = kwargs["cwd"] / "src" / argv[-1].split("test_")[1]  # the part this run's test is about
        before = code.read_text(encoding="utf-8") == "X = 0\n"
        return subprocess.CompletedProcess(argv, 1, "1 failed in 0.01s", "") if before else passed(argv)

    replace_pytest(monkeypatch, runner)

    assert check_commits(repo.path, CFG, base, "HEAD") == []
    assert busy == [True] * 4


def test_a_run_that_dies_gives_the_seat_back(repo, seats):
    """A real pytest that closes its own process before its summary, twice, as one killed from outside would."""
    base, _commit = fix(repo, test="import os\n\ndef test_part():\n    os._exit(3)\n")

    [refusal] = check_commits(repo.path, CFG, base, "HEAD")

    assert "did not conclude, twice" in str(refusal) and "busy" not in str(refusal)
    free = take(seats)
    assert free is not None
    free.release()


def test_a_run_killed_for_its_time_limit_gives_the_seat_back(repo, seats, monkeypatch):
    base, _commit = fix(repo)

    def runner(argv, kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    replace_pytest(monkeypatch, runner)

    [refusal] = check_commits(repo.path, CFG, base, "HEAD")

    assert "timed out" in str(refusal)
    free = take(seats)
    assert free is not None
    free.release()


def test_a_busy_computer_is_said_as_such_and_not_as_a_failing_test(repo, seats, monkeypatch):
    base, _commit = fix(repo)
    other = take(seats)
    started = []
    monkeypatch.setattr(regress, "SLOT_WAIT", 0.2)
    replace_pytest(monkeypatch, lambda argv, kwargs: started.append(argv) or passed(argv))

    [refusal] = check_commits(repo.path, CFG, base, "HEAD")

    other.release()
    assert "this computer was busy, this is not a test result" in str(refusal)
    assert "do not pass" not in str(refusal) and started == []


def test_a_red_test_is_not_blamed_on_the_computer(repo, seats):
    base, _commit = fix(repo, test="def test_part():\n    assert False\n")

    [refusal] = check_commits(repo.path, CFG, base, "HEAD")

    assert "do not pass after the fix" in str(refusal) and "busy" not in str(refusal)


@pytest.mark.parametrize("env, command", [({"CI": "true"}, PYTEST), ({}, "python -m unittest")])
def test_in_ci_or_for_another_runner_no_seat_is_taken(repo, seats, monkeypatch, env, command):
    _base, commit = fix(repo)
    for name, value in env.items():
        monkeypatch.delenv(heavy_slots.SLOTS_VAR)
        monkeypatch.setenv(name, value)
    marks = []

    def run(argv, **kwargs):
        if isinstance(argv, list) and argv[1:2] == ["-m"]:
            marks.append(kwargs["env"].get(heavy_slots.HELD_VAR))
            return passed(argv)
        return REAL_RUN(argv, **kwargs)

    monkeypatch.setattr(regress.subprocess, "run", run)

    regress._run(repo.path, commit, ["tests/test_part.py"], command, commit)

    assert marks == [None] and not seats.exists()
