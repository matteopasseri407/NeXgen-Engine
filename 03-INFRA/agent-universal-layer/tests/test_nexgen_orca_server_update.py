"""The headless Orca server update: a signed package, a healthy restart, and the way back.

Only a Linux install that runs the server from a user unit is touched: the desktop app has its
own updater. Every download, restart and health probe here is a fake, so nothing real is moved.
The Linux logic is proven on every system: each test pins the platform the code looks at, so the
suite says the same thing on Windows and on Linux.
"""
from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

from nexgen_core import orca_server_update

ARCH = "x64"
ASSET = f"orca-server-linux-{ARCH}.tar.gz"
SUMS = "orca-server-sha256sums.txt"


def _tarball(version: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        body = f"#!/bin/sh\necho orca {version}\n".encode()
        info = tarfile.TarInfo("bin/orca-ide")
        info.size, info.mode = len(body), 0o755
        archive.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


def _machine(tmp_path: Path, monkeypatch, version: str = "1.2.3") -> tuple[Path, Path, Path]:
    """A home with the server unit, on a machine that answers as the Linux the update manages."""
    monkeypatch.setattr(orca_server_update, "_systemd_host", lambda: True)
    monkeypatch.setattr(orca_server_update, "_arch", lambda: ARCH)
    home = tmp_path / "home"
    unit = home / ".config" / "systemd" / "user" / "orca-serve.service"
    unit.parent.mkdir(parents=True)
    current = home / ".local" / "opt" / f"orca-server-v{version}"
    current.mkdir(parents=True)
    (current / "bin").mkdir()
    (current / "bin" / "orca-ide").write_text("old", encoding="utf-8")
    unit.write_text(f"[Service]\nExecStart={current}/bin/orca-ide serve\n", encoding="utf-8")
    return home, unit, current


def _release(version: str = "1.3.0", package: bytes | None = None) -> dict:
    package = package if package is not None else _tarball(version)
    digest = hashlib.sha256(package).hexdigest()

    def fetch_json(url):
        assert "releases/latest" in url
        return {"tag_name": f"v{version}"}

    def fetch_text(url):
        assert url.endswith(SUMS)
        return f"{digest}  {ASSET}\n"

    def download(url, destination: Path):
        assert url.endswith(ASSET)
        Path(destination).write_bytes(package)

    return {"fetch_json": fetch_json, "fetch_text": fetch_text, "download": download}


def _runner(calls: list[list[str]], *, result: int = 0):
    def run(argv, *, timeout=60):
        calls.append([str(word) for word in argv])
        return result, ""

    return run


def test_a_machine_without_the_server_unit_is_left_alone(tmp_path):
    result = orca_server_update.run(home=tmp_path / "home", state_dir=tmp_path / "state",
                                    fetch_json=lambda _url: (_ for _ in ()).throw(AssertionError("network")))

    assert result["status"] == "skipped"
    assert "server" in result["why"]


def test_a_machine_that_keeps_no_user_units_is_left_alone_even_with_the_unit_file(tmp_path, monkeypatch):
    """Windows and macOS: a matching unit on disk is still not an install this update may move."""
    home, unit, _current = _machine(tmp_path, monkeypatch)
    monkeypatch.setattr(orca_server_update, "_systemd_host", lambda: False)
    before = unit.read_text(encoding="utf-8")

    result = orca_server_update.run(home=home, state_dir=tmp_path / "state",
                                    fetch_json=lambda _url: (_ for _ in ()).throw(AssertionError("network")))

    assert result["status"] == "skipped"
    assert "Linux" in result["why"]
    assert unit.read_text(encoding="utf-8") == before


def test_check_reports_a_newer_version_and_moves_nothing(tmp_path, monkeypatch):
    home, unit, _current = _machine(tmp_path, monkeypatch)
    before = unit.read_text(encoding="utf-8")

    result = orca_server_update.run(home=home, state_dir=tmp_path / "state", check=True, **_release())

    assert result["status"] == "would_update"
    assert result["before"] == "1.2.3" and result["latest"] == "1.3.0"
    assert unit.read_text(encoding="utf-8") == before


def test_a_package_whose_checksum_is_wrong_is_refused(tmp_path, monkeypatch):
    home, unit, _current = _machine(tmp_path, monkeypatch)
    release = _release()
    release["fetch_text"] = lambda _url: f"{'0' * 64}  {ASSET}\n"
    before = unit.read_text(encoding="utf-8")

    result = orca_server_update.run(home=home, state_dir=tmp_path / "state",
                                    fetch_json=release["fetch_json"], fetch_text=release["fetch_text"],
                                    download=release["download"], health=lambda *_a: (True, ""),
                                    runner=_runner([]))

    assert result["status"] == "error"
    assert "sha256" in result["why"]
    assert unit.read_text(encoding="utf-8") == before


def test_an_unhealthy_new_version_puts_the_old_unit_back(tmp_path, monkeypatch):
    home, unit, current = _machine(tmp_path, monkeypatch)
    calls: list[list[str]] = []
    health_answers = iter([(False, "runtime not ready"), (True, "old ready")])

    result = orca_server_update.run(
        home=home, state_dir=tmp_path / "state", **_release(),
        runner=_runner(calls), health=lambda *_args: next(health_answers),
    )

    assert result["status"] == "rolled_back"
    assert str(current) in unit.read_text(encoding="utf-8")
    assert "runtime not ready" in result["why"]
    restarts = [call for call in calls if "restart" in call]
    assert len(restarts) == 2


def test_a_healthy_new_version_keeps_the_previous_folder_and_removes_the_older_one(tmp_path, monkeypatch):
    home, unit, current = _machine(tmp_path, monkeypatch)
    older = home / ".local" / "opt" / "orca-server-v1.1.0"
    older.mkdir()
    calls: list[list[str]] = []

    result = orca_server_update.run(
        home=home, state_dir=tmp_path / "state", **_release(),
        runner=_runner(calls), health=lambda *_args: (True, "ready 1.3.0"),
    )

    new = home / ".local" / "opt" / "orca-server-v1.3.0"
    assert result["status"] == "updated"
    assert str(new) in unit.read_text(encoding="utf-8")
    assert current.is_dir() and new.is_dir()
    assert not older.exists()
