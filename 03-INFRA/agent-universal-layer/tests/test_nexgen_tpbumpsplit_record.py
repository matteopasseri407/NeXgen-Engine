"""Committing and remembering a bump moved out of thirdparty_bump: same names, same behavior."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import thirdparty_bump as bump  # noqa: E402
from nexgen_core import thirdparty_bump_record as record  # noqa: E402

DIRS = ("03-INFRA", "agent-universal-layer")


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@localhost",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@localhost"}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


def test_every_name_is_still_importable_from_thirdparty_bump():
    for name in ("APPLIED_FILE_NAME", "APPLIED_KEEP_DAYS", "_short_name", "_commit_manifests", "_record_applied"):
        assert getattr(bump, name) is getattr(record, name)
    assert record.APPLIED_FILE_NAME == "third-party-applied.json" and record.APPLIED_KEEP_DAYS == 30


def test_the_commit_names_the_pins_and_takes_only_the_two_manifests(tmp_path: Path):
    vault = tmp_path / "vault"
    skills, mcp = vault.joinpath(*DIRS, "skills"), vault.joinpath(*DIRS, "mcp")
    skills.mkdir(parents=True)
    mcp.mkdir(parents=True)
    (skills / "skills.manifest.yaml").write_text("skills: {}\n", encoding="utf-8")
    (mcp / "manifest.yaml").write_text("servers: {}\n", encoding="utf-8")
    (vault / "notes.md").write_text("mine\n", encoding="utf-8")
    _git(vault, "init", "-b", "main")
    _git(vault, "config", "user.name", "T")
    _git(vault, "config", "user.email", "t@localhost")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-m", "base")
    (skills / "skills.manifest.yaml").write_text("skills: {a: 1}\n", encoding="utf-8")
    (vault / "notes.md").write_text("mine, edited\n", encoding="utf-8")
    assert record._commit_manifests(vault, [{"what": "skill 'a' (github o/r)"}, {"what": "MCP server 'b' (npm p)"}]) is True
    assert _git(vault, "log", "-1", "--format=%s") == "chore(pins): guardian auto-bump a, b"
    assert _git(vault, "show", "--name-only", "--format=", "HEAD") == "03-INFRA/agent-universal-layer/skills/skills.manifest.yaml"
    assert record._short_name("MCP server 'b' (npm p)") == "b"


def test_what_moved_is_remembered_once_and_forgotten_after_thirty_days(tmp_path: Path):
    item = {"what": "skill 'a'", "upstream": "n1"}
    record._record_applied(tmp_path, [item])
    record._record_applied(tmp_path, [item])
    path = tmp_path / "nexgen" / record.APPLIED_FILE_NAME
    entries = json.loads(path.read_text(encoding="utf-8"))["applied"]
    assert [(e["what"], e["new"]) for e in entries] == [("skill 'a'", "n1")]
    old = {"applied": [{"what": "skill 'z'", "new": "x", "at": time.time() - 31 * 86400}]}
    path.write_text(json.dumps(old), encoding="utf-8")
    record._record_applied(tmp_path, [item])
    assert [e["what"] for e in json.loads(path.read_text(encoding="utf-8"))["applied"]] == ["skill 'a'"]
