"""The sudo grant a 3.x server install left: named with the command that removes it, never removed by the engine."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n, retired_leftovers  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _grant(tmp_path: Path) -> Path:
    path = tmp_path / "sudoers.d" / "nexgen-agents"
    path.parent.mkdir()
    path.write_text("agent ALL=(root) NOPASSWD: /usr/bin/docker ps\n", encoding="utf-8")
    return path


def _check(tmp_path: Path, path: Path, linux: bool = True):
    return retired_leftover_checks.check_sudo_grant(tmp_path / "state", path=path, linux=linux)


def test_the_grant_is_named_with_the_command_to_remove_it(tmp_path):
    path = _grant(tmp_path)

    outcome = _check(tmp_path, path)

    assert outcome.severity == Severity.WARN and outcome.shown
    assert f"sudo rm {path.as_posix()}" in outcome.action


def test_neither_the_check_nor_the_sync_removes_it(tmp_path):
    path = _grant(tmp_path)

    _check(tmp_path, path)
    retired_leftovers.retire(tmp_path / "home", tmp_path / "state", lambda _line: None)

    assert path.is_file()


def test_no_grant_or_not_linux_gives_no_line(tmp_path):
    assert _check(tmp_path, tmp_path / "sudoers.d" / "nexgen-agents") is None
    assert _check(tmp_path, _grant(tmp_path), linux=False) is None


@pytest.mark.parametrize("installed_here", [True, False])
def test_a_folder_that_cannot_be_read_is_judged_by_the_copy_the_install_kept(tmp_path, monkeypatch, installed_here):
    path = _grant(tmp_path)
    if installed_here:
        kept = tmp_path / "state" / "sudoers" / "nexgen-agents"
        kept.parent.mkdir(parents=True)
        kept.write_text("# copy\n", encoding="utf-8")
    real_stat = os.stat

    def refused(target, *args, **kwargs):
        if str(target) == str(path):
            raise PermissionError(13, "denied")
        return real_stat(target, *args, **kwargs)

    monkeypatch.setattr(retired_leftover_checks.os, "stat", refused)

    outcome = _check(tmp_path, path)

    assert (outcome is not None) is installed_here
