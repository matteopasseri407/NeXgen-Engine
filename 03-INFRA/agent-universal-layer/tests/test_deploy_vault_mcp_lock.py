"""A write never goes on without the vault lock.

Windows gives up on its own after a few tries; the server used to carry on anyway, so under many writers
two could write at once. The system call is replaced here, so the test runs the Windows path anywhere.
"""
from __future__ import annotations

import sys
import time
import types
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server.vault import VaultService  # noqa: E402


def _windows_where_the_lock_is_always_taken(monkeypatch) -> None:
    def locking(_fd, mode, _bytes):
        if mode != 0:
            raise OSError("the region is locked by another process")

    clock = iter(range(0, 10_000_000, 100))
    monkeypatch.setitem(sys.modules, "msvcrt", types.SimpleNamespace(locking=locking, LK_LOCK=1, LK_NBLCK=2, LK_UNLCK=0))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(time, "monotonic", lambda: float(next(clock)))
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)


def test_a_lock_that_cannot_be_taken_refuses_the_write(tmp_path, monkeypatch):
    service = VaultService.__new__(VaultService)
    service._settings = types.SimpleNamespace(git_dir=tmp_path, vault_root=tmp_path)
    ran = []
    _windows_where_the_lock_is_always_taken(monkeypatch)

    with pytest.raises(RuntimeError, match="retry"), service._write_lock():
        ran.append("wrote without the lock")

    assert ran == []
