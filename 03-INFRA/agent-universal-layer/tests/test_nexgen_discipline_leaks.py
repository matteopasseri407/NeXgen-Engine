"""The gate runs the repository's leak scan on every commit a push would publish.

CI scans each new commit, so a value that one commit adds and a later one removes still
turns the pull request red. The forbidden path is built in pieces: written out, it would
make this file itself a finding.
"""
import shutil
from pathlib import Path

import pytest
from nexgen_core.discipline.cli import main

SCAN_DIR = "03-INFRA/agent-universal-layer/leak-scan"
SHIPPED = Path(__file__).resolve().parents[1] / "leak-scan"
FORBIDDEN = "/ho" + "me/" + "someone"
#: Stands in for the scanner: it records the range it is asked for and refuses on cue.
RECORDER = """import pathlib, subprocess, sys
args = sys.argv[1:]
repo, spec = args[args.index("--repo") + 1], args[args.index("--commit-range") + 1]
with open(pathlib.Path(repo, ".git", "asked.txt"), "a", encoding="utf-8") as log:
    log.write(spec + "\\n")
shown = subprocess.run(["git", "-C", repo, "log", "-p", "--format=%B", spec], capture_output=True, text=True).stdout
if "LEAK-HERE" in shown:
    print("[leak-scan] BLOCKING leaks found:")
    sys.exit(1)
"""


def publish(repo):
    """Everything committed so far is on a remote."""
    repo.git("update-ref", "refs/remotes/origin/main", repo.git("rev-parse", "HEAD"))


def scanned(repo):
    log = repo.path / ".git" / "asked.txt"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


@pytest.fixture
def recorder(repo, monkeypatch):
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    repo.write(f"{SCAN_DIR}/leak_scan.py", RECORDER)
    repo.write(f"{SCAN_DIR}/gitleaks.toml", "")
    repo.commit("add the scanner")
    publish(repo)
    return repo


def test_every_unpublished_commit_is_scanned_and_a_published_one_is_not(recorder, capsys):
    recorder.write("a.txt", "one\n")
    first = recorder.commit("first")
    recorder.write("a.txt", "two\n")
    second = recorder.commit("second")

    assert main(["gate"]) == 0

    assert scanned(recorder) == [f"{first}^!", f"{second}^!"]


def test_a_value_removed_by_a_later_commit_is_still_refused(recorder, capsys):
    recorder.write("a.txt", "LEAK-HERE\n")
    added = recorder.commit("add it")
    recorder.write("a.txt", "clean\n")
    recorder.commit("remove it")

    assert main(["gate"]) == 1

    out = capsys.readouterr().out
    assert f"commit {added[:8]}" in out and "BLOCKING" in out


def test_a_merge_commit_message_is_scanned_too(recorder, capsys):
    recorder.git("checkout", "-q", "-b", "side")
    recorder.write("side.txt", "s\n")
    recorder.commit("side work")
    recorder.git("checkout", "-q", "main")
    recorder.git("merge", "-q", "--no-ff", "-m", "merge LEAK-HERE", "side")

    assert main(["gate"]) == 1


def test_a_scanner_that_cannot_run_refuses_once(recorder, capsys):
    recorder.write(f"{SCAN_DIR}/leak_scan.py", "import sys\nsys.exit('[leak-scan] ABORT: no scanner')\n")
    recorder.commit("first")
    recorder.write("a.txt", "x\n")
    recorder.commit("second")

    assert main(["gate"]) == 1

    assert capsys.readouterr().out.count("ABORT: no scanner") == 1


def test_a_project_without_a_leak_scan_is_not_asked_for_one(repo, capsys):
    publish(repo)
    repo.write("a.txt", f"{FORBIDDEN}\n")
    repo.commit("add a path")

    assert main(["gate"]) == 0


@pytest.mark.skipif(not shutil.which("gitleaks"), reason="needs the real gitleaks")
def test_the_shipped_rules_refuse_a_home_path_committed_locally(repo, monkeypatch, capsys):
    monkeypatch.setenv("NEXGEN_GATE_MEMORY", "0")
    for name in ("leak_scan.py", "gitleaks.toml"):
        repo.write(f"{SCAN_DIR}/{name}", (SHIPPED / name).read_text(encoding="utf-8"))
    repo.commit("add the scanner")
    publish(repo)
    repo.write("tests/test_place.py", f'CWD = "{FORBIDDEN}"\n')
    repo.commit("add a made-up folder")

    assert main(["gate"]) == 1

    assert "rule:nexgen-personal-home-linux" in capsys.readouterr().out
