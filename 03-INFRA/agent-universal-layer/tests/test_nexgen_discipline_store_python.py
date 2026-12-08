"""`discipline init` and `check_engine` warn about a Python from the Microsoft Store, and only warn."""
import subprocess
import sys
from pathlib import Path

import check_engine
import pytest
from nexgen_core.discipline import scaffold
from nexgen_core.processes import is_store_python

STORE = r"D:\profile\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.12_abc"


def venv(tmp_path: Path, home: str) -> str:
    root = tmp_path / "venv"
    (root / "Scripts").mkdir(parents=True)
    (root / "pyvenv.cfg").write_text(f"home = {home}\nversion = 3.12.10\n", encoding="utf-8")
    return str(root / "Scripts" / "python.exe")


@pytest.mark.parametrize("interpreter, expected", [
    (STORE + r"\python.exe", True),
    (r"C:\Program Files\WindowsApps\PythonSoftwareFoundation.Python.3.12_1\python3.12.exe", True),
    (r"D:\profile\AppData\Roaming\uv\python\cpython-3.13\python.exe", False),
    ("/usr/bin/python3", False),
])
def test_an_interpreter_under_windowsapps_is_recognised(interpreter, expected):
    assert is_store_python(interpreter) is expected


def test_a_venv_built_on_the_store_python_is_recognised(tmp_path):
    assert is_store_python(venv(tmp_path, STORE)) is True


def test_a_venv_built_on_another_python_is_not(tmp_path):
    assert is_store_python(venv(tmp_path, r"C:\Python313")) is False


@pytest.mark.parametrize("store", [True, False])
def test_init_warns_in_one_line_and_still_protects_the_project(repo, monkeypatch, store):
    monkeypatch.setattr(scaffold, "is_store_python", lambda interpreter: store)
    lines, protected = scaffold.init_project(repo.path, "python -V")
    warnings = [line for line in lines if "Microsoft Store" in line]
    assert protected is True
    assert len(warnings) == (1 if store else 0)
    assert all("\n" not in line and "in blocco" in line for line in warnings)


@pytest.mark.parametrize("store", [True, False])
def test_check_engine_warns_and_still_runs_its_gates(monkeypatch, capsys, store):
    ran = []

    def fake(command, **kwargs):
        ran.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(check_engine, "is_store_python", lambda interpreter: store)
    monkeypatch.setattr(check_engine.subprocess, "run", fake)
    monkeypatch.setattr(sys, "argv", ["check_engine.py"])
    assert check_engine.main() == 0
    assert len(ran) == 3
    assert capsys.readouterr().err.count("Microsoft Store") == (1 if store else 0)
