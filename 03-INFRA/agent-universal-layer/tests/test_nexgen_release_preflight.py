"""`nexgen release preflight`: the body itself, with git and the lint gate replaced by fakes.

The dispatch is covered by the maintainer tests, which stub the body out. Here the body runs on a
throwaway repository folder, and every program it would start answers from a table.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import release  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture
def fake_repo(tmp_path: Path, monkeypatch):
    """A repository folder the preflight believes it lives in, and the answers of the programs it starts."""
    scripts = tmp_path / "03-INFRA" / "scripts"
    (scripts / "nexgen_core").mkdir(parents=True)
    (tmp_path / "VERSION").write_text("2.0.0\n", encoding="utf-8")
    monkeypatch.setattr(release, "__file__", str(scripts / "nexgen_core" / "release.py"))
    answers = {"tag": (0, "v1.9.0\nv1.0.0\nnot-a-version\n"), "grep": (1, ""), "lint": (0, "")}
    asked: list[str] = []

    def run(argv, **_kwargs):
        kind = "lint" if str(argv[-1]).endswith("ruff_baseline_check.py") else argv[3]
        asked.append(kind)
        code, out = answers[kind]
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    return tmp_path, answers, asked


def test_a_clean_tree_is_ready_to_tag(fake_repo, capsys) -> None:
    _repo, _answers, asked = fake_repo
    assert release._preflight() == 0
    out = capsys.readouterr()
    assert "Ready to tag." in out.out and out.err == ""
    for line in ("VERSION is 2.0.0", "newer than v1.9.0", "no transitional launcher twins",
                 "no private tooling in the tree", "lint gate passes"):
        assert line in out.out
    assert asked == ["tag", "grep", "lint"]


def test_every_forgotten_thing_is_named_and_refuses(fake_repo, capsys) -> None:
    repo, answers, _asked = fake_repo
    (repo / "03-INFRA" / "scripts" / "old-launcher.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    answers["tag"] = (0, "v2.0.0\n")
    answers["grep"] = (0, "tools/private.py\n")
    answers["lint"] = (1, "finding")
    assert release._preflight() == 1
    err = capsys.readouterr().err
    for line in ("is not newer than the newest tag v2.0.0", "old-launcher.sh",
                 "private maintainer tooling reached the public tree: tools/private.py",
                 "the lint gate does not pass", "4 thing(s) to settle"):
        assert line in err


def test_a_version_that_is_not_one_is_refused(fake_repo, capsys) -> None:
    repo, answers, _asked = fake_repo
    (repo / "VERSION").write_text("next\n", encoding="utf-8")
    answers["tag"] = (0, "")
    assert release._preflight() == 1
    assert "VERSION is not a version: 'next'" in capsys.readouterr().err
