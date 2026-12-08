"""A test run that dies is not a test run that failed.

A process closed from outside exits 1 with nothing printed, which looked exactly like "the test fails
without the fix". The runner here is a pretend `pytest` module, started for real by the gate, that
does what each scenario asks according to the code it finds in the tree it is run in.
"""
import os
from pathlib import Path

import pytest
from nexgen_core.discipline.config import Config
from nexgen_core.discipline.regress import check_commits

CFG = Config(review_paths=("src/*",))

FAKE_PYTEST = """\
import os, pathlib, sys
side = "after" if "a + b" in pathlib.Path("src/calc.py").read_text() else "before"
log = pathlib.Path(os.environ["FAKE_PYTEST_LOG"])
seen = log.read_text().split() if log.exists() else []
log.write_text(" ".join([*seen, side]))
plan = os.environ["FAKE_PYTEST_" + side.upper()].split(",")
what = plan[min(seen.count(side), len(plan) - 1)]
if what == "dies":
    os._exit(1)
out, code = {
    "passes": ("1 passed in 0.01s", 0),
    "passes-silently": ("", 0),
    "fails": ("FAILED tests/test_calc.py::test_add\\n1 failed in 0.01s", 1),
    "setup-error": ("===== 1 error in 65.00s (0:01:05) =====", 1),
    "collection-error": ("!!! Interrupted: 1 error during collection !!!\\n1 error in 0.01s", 2),
    "conftest-error": ("ImportError while loading conftest 'x/conftest.py'.", 4),
    "nothing-collected": ("no tests ran in 0.01s", 5),
    "half-a-run": ("tests/test_calc.py ..F", 1),
    "internal-error": ("INTERNALERROR> boom", 3),
}[what]
print(out)
sys.exit(code)
"""


@pytest.fixture
def fix_commit(repo, monkeypatch, tmp_path_factory):
    """A repository with one fix to prove, and the pretend runner first on the import path."""
    tools = tmp_path_factory.mktemp("fake-runner")
    (tools / "pytest.py").write_text(FAKE_PYTEST, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tools))
    monkeypatch.setenv("FAKE_PYTEST_LOG", str(tools / "log"))
    repo.write("src/calc.py", "def add(a, b):\n    return a - b\n")
    base = repo.commit("add calc")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.write("src/calc.py", "def add(a, b):\n    return a + b\n")
    repo.write("tests/test_calc.py", "def test_add():\n    pass\n")
    repo.commit("fix: add subtracted instead of adding")

    def judge(after="passes", before="fails"):
        monkeypatch.setenv("FAKE_PYTEST_AFTER", after)
        monkeypatch.setenv("FAKE_PYTEST_BEFORE", before)
        (tools / "log").unlink(missing_ok=True)
        found = [str(v) for v in check_commits(repo.path, CFG, base, "HEAD")]
        runs = (tools / "log").read_text().split() if (tools / "log").exists() else []
        return found, runs

    return judge


def remembered() -> int:
    return len(list(Path(os.environ["NEXGEN_GATE_MEMORY_DIR"]).glob("*.json")))


@pytest.mark.parametrize("before", ["dies", "half-a-run", "internal-error"])
def test_a_run_before_the_fix_that_never_concludes_proves_nothing(fix_commit, before):
    found, runs = fix_commit(before=before)
    assert runs == ["after", "before", "before"], "it is repeated once"
    assert len(found) == 1 and "was closed" in found[0]
    assert remembered() == 0


def test_a_run_after_the_fix_that_dies_twice_is_refused_as_closed(fix_commit):
    found, runs = fix_commit(after="dies")
    assert runs == ["after", "after"]
    assert len(found) == 1 and "was closed" in found[0]
    assert remembered() == 0


@pytest.mark.parametrize("after, before", [("dies,passes", "fails"), ("passes", "dies,fails")])
def test_a_run_that_concludes_the_second_time_counts(fix_commit, after, before):
    found, runs = fix_commit(after=after, before=before)
    assert found == []
    assert len(runs) == 3
    assert remembered() == 1


@pytest.mark.parametrize("before", ["fails", "setup-error", "collection-error", "conftest-error"])
def test_a_failure_pytest_reports_itself_is_a_proof(fix_commit, before):
    found, runs = fix_commit(before=before)
    assert found == []
    assert runs == ["after", "before"]
    assert remembered() == 1


def test_a_run_before_the_fix_where_nothing_failed_is_not_a_proof(fix_commit):
    found, runs = fix_commit(before="nothing-collected")
    assert runs == ["after", "before"]
    assert len(found) == 1 and "nothing failed" in found[0]


def test_a_green_without_a_summary_is_not_remembered(fix_commit):
    found, _ = fix_commit(after="passes-silently")
    assert found == []
    assert remembered() == 0


def test_a_quiet_project_setting_does_not_hide_the_summary(repo):
    """`-q` in the project's `addopts` plus the gate's own `-q` made pytest print no summary at all."""
    repo.write("pytest.ini", "[pytest]\naddopts = -q --color=yes\n")
    repo.write("src/__init__.py", "")
    repo.write("src/calc.py", "def add(a, b):\n    return a - b\n")
    base = repo.commit("add calc")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.write("src/calc.py", "def add(a, b):\n    return a + b\n")
    repo.write("tests/test_calc.py", "from src.calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n")
    repo.commit("fix: add subtracted instead of adding")
    assert check_commits(repo.path, CFG, base, "HEAD") == []
    assert remembered() == 1
