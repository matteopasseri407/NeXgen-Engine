"""The dependency watch's two git probes: one owner, one spawn, the right argv, no window.

`depwatch` asks a remote what its HEAD is and what its highest plain tag is. Both are
the same shape (one `git ls-remote`, one timeout, "unreachable right now" as None), so
the spawn is written once in `nexgen_core.depwatch_git`. These tests pin what git is
asked, how each answer is read, and that the spawn carries `no_window_kwargs()`: the
periodic beat has no console of its own, so a console child of it would flash a window
that steals focus, unattended and every time.

Only `subprocess.run` is faked: no network, no git server, no real repository. The owner
module is imported inside the tests that need it, so this file also runs against the code
before the extraction, where the flag tests must fail for the missing flags themselves.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

INFRA = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(INFRA / "scripts"))

from nexgen_core import depwatch, processes  # noqa: E402

SHA = "b" * 40
TAGS = "\n".join(f"abc\trefs/tags/{t}" for t in (
    "v2.9.0", "v2.11.99", "v2.11.481", "v2.11.100", "v2.10", "nightly", "v3.0.0-rc1",
))


def _owner() -> ModuleType:
    """`nexgen_core.depwatch_git`, which owns both probes."""
    from nexgen_core import depwatch_git

    return depwatch_git


def _spy(monkeypatch, stdout: str = "", returncode: int = 0) -> list[tuple[list[str], dict]]:
    """Record every `git` invocation, patching the seam `depwatch` re-exports to its tests.

    The two modules share one `subprocess` object, so this sees the owner's spawns too.
    """
    calls: list[tuple[list[str], dict]] = []

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return subprocess.CompletedProcess(argv, returncode, stdout, "")

    monkeypatch.setattr(depwatch.subprocess, "run", fake_run)
    return calls


def test_the_head_probe_asks_git_for_one_ref_and_reads_the_commit(monkeypatch):
    calls = _spy(monkeypatch, f"{SHA}\tHEAD\n")
    assert _owner().remote_head("acme/demo") == SHA
    ((argv, kwargs),) = calls
    assert argv == ["git", "ls-remote", "https://github.com/acme/demo.git", "HEAD"]
    assert kwargs["timeout"] == _owner().GIT_LS_REMOTE_TIMEOUT_SECONDS == 8
    assert kwargs["stdin"] == subprocess.DEVNULL
    assert kwargs["check"] is False
    assert kwargs["text"] is True and kwargs["encoding"] == "utf-8" and kwargs["errors"] == "replace"


def test_the_tag_probe_reads_every_ref_and_keeps_the_highest_plain_version(monkeypatch):
    calls = _spy(monkeypatch, TAGS)
    assert _owner().latest_tag("acme/demo") == "2.11.481"
    ((argv, kwargs),) = calls
    assert argv == ["git", "ls-remote", "--tags", "--refs", "https://github.com/acme/demo.git"]
    assert kwargs["timeout"] == 8


def test_a_repo_written_as_a_full_url_is_asked_exactly_as_written(monkeypatch):
    calls = _spy(monkeypatch, f"{SHA}\tHEAD\n")
    assert _owner().remote_head("git@example.com:me/repo.git") == SHA
    assert calls[0][0][2] == "git@example.com:me/repo.git"


def test_both_probes_spawn_git_through_the_no_window_runner(monkeypatch):
    """The bug this pins: unattended, each probe flashed a console window that stole focus.

    Both probes go through one runner, and that runner carries the platform's no-window
    kwargs: empty on POSIX, flags on Windows.
    """
    calls = _spy(monkeypatch, f"{SHA}\tHEAD\n")
    depwatch._git_ls_remote_head("acme/demo")
    depwatch._git_latest_tag("acme/demo")
    assert len(calls) == 2
    for argv, kwargs in calls:
        assert argv[0] == "git"
        assert set(processes.no_window_kwargs()) <= set(kwargs)


@pytest.mark.skipif(os.name != "nt", reason="hidden consoles are a Windows behavior")
def test_both_probes_carry_the_windows_no_window_flags(monkeypatch):
    monkeypatch.setattr(processes, "_has_console", lambda: False)  # the case the flags exist for
    calls = _spy(monkeypatch, f"{SHA}\tHEAD\n")
    depwatch._git_ls_remote_head("acme/demo")
    depwatch._git_latest_tag("acme/demo")
    assert len(calls) == 2
    for _argv, kwargs in calls:
        assert kwargs["creationflags"] & 0x08000000
        assert "startupinfo" in kwargs


def test_a_git_that_refuses_or_prints_nothing_reports_nothing(monkeypatch):
    _spy(monkeypatch, returncode=128)
    assert _owner().remote_head("acme/demo") is None
    assert _owner().latest_tag("acme/demo") is None

    _spy(monkeypatch, "   \n")
    assert _owner().remote_head("acme/demo") is None

    _spy(monkeypatch, "")
    assert _owner().latest_tag("acme/demo") is None


@pytest.mark.parametrize("failure", ["timeout", "missing"])
def test_a_git_that_cannot_run_reports_nothing(monkeypatch, failure):
    def explode(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("git", 8) if failure == "timeout" else OSError("git is not on PATH")

    monkeypatch.setattr(depwatch.subprocess, "run", explode)
    assert _owner().remote_head("acme/demo") is None
    assert _owner().latest_tag("acme/demo") is None


def test_depwatch_still_names_the_owner_probes_for_its_callers_and_tests():
    assert depwatch._git_ls_remote_head is _owner().remote_head
    assert depwatch._git_latest_tag is _owner().latest_tag
    assert hasattr(depwatch, "subprocess"), "the probe tests patch depwatch.subprocess.run"
