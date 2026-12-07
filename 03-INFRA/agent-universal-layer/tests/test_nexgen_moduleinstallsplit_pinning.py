"""Pinning del comportamento attuale di module_install prima dello split.

Solo home finte in tmp_path, mai la home vera, mai installazioni reali
fuori dalla sandbox, mai rete.
"""
from __future__ import annotations

import inspect
import shutil
import subprocess
import sys
from pathlib import Path

from nexgen_core import module_install
from nexgen_core.module_install import (
    check_requirements,
    install_declared_modules,
    install_module,
    install_systemd_units,
    shim_path,
    uninstall_module,
)
from nexgen_core.modules import ModuleDef, ModuleProvides, ModuleRequires


def _fake_module(tmp_path: Path, name: str = "pin-demo") -> ModuleDef:
    src = tmp_path / "src" / "bin"
    src.mkdir(parents=True, exist_ok=True)
    target = src / "entry"
    target.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    return ModuleDef(
        id=name,
        label="Pin",
        kind="feature",
        states=("absent", "local"),
        provides=ModuleProvides(shims=((name, str(target)),)),
        requires=ModuleRequires(),
    )


def test_check_requirements_on_fake_home_returns_outcome(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    empty = ModuleDef(id="pin-empty", label="P", kind="feature", states=("absent", "local"))
    assert check_requirements(empty, home) == []

    missing = ModuleDef(
        id="pin-missing",
        label="P",
        kind="feature",
        states=("absent", "local"),
        requires=ModuleRequires(binaries=("questo-binario-non-esiste-davvero-xyz",)),
    )
    unmet = check_requirements(missing, home)
    assert unmet
    assert any(u.kind == "binary" and u.blocks_install for u in unmet)


def test_uninstall_on_fake_module_cleans(tmp_path: Path) -> None:
    module = _fake_module(tmp_path)
    home = tmp_path / "home"
    installed = install_module(module, home=home)
    assert installed
    shim = shim_path(home / ".local" / "bin", "pin-demo")
    assert shim.is_file()

    removed = uninstall_module(module, home=home)
    assert removed
    assert not shim.exists()

    assert uninstall_module(module, home=home) == []


def test_install_on_fake_home_is_idempotent(tmp_path: Path) -> None:
    module = _fake_module(tmp_path, name="pin-idem")
    home = tmp_path / "home"
    first = install_module(module, home=home)
    second = install_module(module, home=home)
    assert first and not second


def test_public_signatures_unchanged() -> None:
    assert list(inspect.signature(install_module).parameters) == [
        "module", "home", "engine_root", "dry_run", "log",
    ]
    assert list(inspect.signature(uninstall_module).parameters) == [
        "module", "home", "dry_run", "log",
    ]
    assert list(inspect.signature(check_requirements).parameters) == ["module", "home"]
    assert list(inspect.signature(install_declared_modules).parameters) == [
        "states", "home", "engine_root", "dry_run", "log",
    ]
    # I tre entry point restano funzioni pubbliche del modulo.
    for name in ("install_module", "uninstall_module", "check_requirements"):
        assert callable(getattr(module_install, name))


def _unit_module(tmp_path: Path) -> ModuleDef:
    src = tmp_path / "src"
    (src / "systemd").mkdir(parents=True, exist_ok=True)
    (src / "systemd" / "pin.service").write_text("[Unit]\nDescription=Pin\n", encoding="utf-8")
    return ModuleDef(
        id="pin-unit",
        label="Pin Unit",
        kind="feature",
        states=("absent", "local"),
        source=str(src),
        provides=ModuleProvides(systemd_units=("systemd/pin.service",)),
        requires=ModuleRequires(),
    )


def test_install_systemd_units_enables_and_reenables(tmp_path: Path, monkeypatch) -> None:
    module = _unit_module(tmp_path)
    home = tmp_path / "home"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/systemctl" if name == "systemctl" else None)

    calls: list[list[str]] = []

    def fake_run(args, **_kwargs):
        calls.append(list(args))
        if "is-enabled" in args:
            return subprocess.CompletedProcess(args, 1, stdout="disabled\n", stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    first = install_systemd_units(module, home)
    assert any("unit pin.service installed" in line for line in first)
    assert any("daemon-reload" in c for c in calls)
    assert any("enable" in c and "pin.service" in c for c in calls)

    calls.clear()
    second = install_systemd_units(module, home)
    assert any("re-enabled disabled unit(s): pin.service" in line for line in second)
    assert any("is-enabled" in c for c in calls)


def test_uninstall_module_stops_units_and_keeps_files_on_failure(tmp_path: Path, monkeypatch) -> None:
    module = _unit_module(tmp_path)
    home = tmp_path / "home"
    unit_dir = home / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True)
    unit_file = unit_dir / "pin.service"
    unit_file.write_text("[Unit]\nDescription=Pin\n", encoding="utf-8")

    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/systemctl" if name == "systemctl" else None)

    calls: list[list[str]] = []

    def fail_stop(args, **_kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="bus down")

    monkeypatch.setattr(subprocess, "run", fail_stop)
    logged: list[str] = []
    actions = uninstall_module(module, home=home, log=logged.append)
    assert any("unit stop/disable failed" in line for line in actions)
    assert logged == actions
    assert unit_file.is_file()

    calls.clear()

    def ok_stop(args, **_kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", ok_stop)
    actions_ok = uninstall_module(module, home=home)
    assert any("unit pin.service removed" in line for line in actions_ok)
    assert not unit_file.exists()
    assert any("daemon-reload" in c for c in calls)
