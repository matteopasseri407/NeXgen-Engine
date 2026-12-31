"""The long proofs do not start while a quick check is already red.

The fake project's proof leaves a mark when it runs, so "not run" is observed and not read off the output.
"""
import subprocess

import pytest
from nexgen_core.discipline import cli

SWALLOW = "def f():\n    try:\n        return 1\n    except Exception:\n        pass\n"


@pytest.fixture
def project(repo, tmp_path_factory, monkeypatch):
    """A repository with one `fix` commit not yet pushed, whose test touches `mark` every time it runs."""
    outside = tmp_path_factory.mktemp("outside")
    for name in ("HOME", "USERPROFILE", "AGENT_STATE_DIR"):
        monkeypatch.setenv(name, str(outside))
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    mark = outside / "long-proof-ran"
    repo.write(".nexgen-discipline.toml", 'review_paths = ["src/*"]\n')
    repo.write("src/part.py", "X = 0\n")
    base = repo.commit("add part")
    repo.git("update-ref", "refs/remotes/origin/main", base)
    repo.write("src/part.py", "X = 1\n")
    repo.write("tests/test_part.py",
               f"from pathlib import Path\n\n\ndef test_part():\n    Path({str(mark)!r}).touch()\n"
               "    from src.part import X\n    assert X == 1\n")
    repo.commit("fix: part")
    repo.mark = mark
    return repo


def gate(capsys, *flags):
    code = cli.main(["gate", *flags])
    return code, capsys.readouterr().out


def test_green_quick_checks_let_the_proofs_run(project, capsys):
    code, said = gate(capsys)
    assert (code, project.mark.exists()) == (0, True)
    assert "NOT RUN" not in said


def test_a_red_static_check_stops_the_proofs_and_says_so(project, capsys):
    project.write("src/quiet.py", SWALLOW)
    project.write("tests/test_quiet.py", "def test_quiet():\n    assert True\n")
    project.commit("add quiet")
    code, said = gate(capsys)
    assert (code, project.mark.exists()) == (1, False)
    assert "NOT RUN: the test proofs of 1 commit(s)" in said
    assert "stopped by the quick check(s): swallow" in said
    assert "OK" not in said.splitlines()


def test_a_commit_without_its_test_stops_the_proofs_of_the_others(project, capsys):
    project.write("src/other.py", "Y = 1\n")
    project.commit("add other")
    code, said = gate(capsys)
    assert (code, project.mark.exists()) == (1, False)
    assert "critical code changed without a test" in said
    assert "stopped by the quick check(s): regress" in said


def test_all_errors_runs_everything_and_stays_red(project, capsys):
    project.write("src/quiet.py", SWALLOW)
    project.write("tests/test_quiet.py", "def test_quiet():\n    assert True\n")
    project.commit("add quiet")
    code, said = gate(capsys, "--all-errors")
    assert (code, project.mark.exists()) == (1, True)
    assert "except block" in said
    assert "NOT RUN" not in said


def test_a_refused_leak_scan_stops_the_proofs(project, capsys):
    scan = "03-INFRA/agent-universal-layer/leak-scan"
    project.write(f"{scan}/leak_scan.py", "import sys\nprint('BLOCKING')\nsys.exit(1)\n")
    project.write(f"{scan}/gitleaks.toml", "")
    code, said = gate(capsys)
    assert (code, project.mark.exists()) == (1, False)
    assert "stopped by the quick check(s): leak" in said


def test_a_new_project_runs_quick_checks_first_and_never_starts_the_smoke_after_a_red_one(project, tmp_path_factory):
    smoke = project.mark.with_name("smoke-ran")
    (project.path / ".nexgen-discipline.toml").unlink()
    project.write("src/quiet.py", SWALLOW)
    project.commit("add quiet")
    assert cli.main(["init", "--smoke", f"python -c \"open({smoke.as_posix()!r}, 'w')\""]) == 0
    project.commit("configure")
    remote = tmp_path_factory.mktemp("remote")
    project.git("init", "-q", "--bare", str(remote))
    with pytest.raises(subprocess.CalledProcessError) as refused:
        project.git("push", str(remote), "main")
    assert "smoke NOT RUN" in refused.value.stderr
    assert not smoke.exists() and not project.mark.exists()
