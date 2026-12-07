"""The installer runs before the engine's environment exists: nothing it imports may need a dependency.

`python -S` starts an interpreter without site-packages, so PyYAML, filelock and every other library
of the engine cannot be imported: the clean machine, without building one.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "03-INFRA" / "scripts"
BOOTSTRAP = SCRIPTS / "nexgen_core" / "bootstrap.py"
REACHED = "PROVISION-REACHED"

# Creating the environment is replaced by a marker: the run stops exactly where the dependencies would arrive.
WRAPPER = f"""
import runpy, sys
sys.path.insert(0, {str(SCRIPTS)!r})
import nexgen_core.runtime as runtime
def stop(*args, **kwargs):
    raise runtime.RuntimeProvisionError({REACHED!r})
runtime.ensure_runtime = stop
for name in ("yaml", "filelock", "tomlkit", "mcp", "pydantic", "anyio"):
    try:
        __import__(name)
    except ImportError:
        continue
    raise SystemExit("the interpreter of this test can import " + name)
sys.argv = [{str(BOOTSTRAP)!r}, *sys.argv[1:]]
runpy.run_path({str(BOOTSTRAP)!r}, run_name="__main__")
"""


def _run(tmp_path: Path, *args: str, root: Path | None = None) -> subprocess.CompletedProcess[str]:
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NEXGEN_", "AGENT_", "PYTHON", "XDG_"))}
    env.update(
        HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "roaming"), LOCALAPPDATA=str(home / "local"),
        NEXGEN_DISABLE_HOST_MUTATIONS="1", PYTHONUTF8="1",
    )
    return subprocess.run(
        [sys.executable, "-S", "-c", WRAPPER, *args, "--root", str(root or tmp_path / "vault")],
        env=env, cwd=home, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


@pytest.mark.parametrize("args", [[], ["--local"], ["--yes", "--json"]])
def test_install_reaches_the_step_that_creates_the_environment(tmp_path: Path, args: list[str]) -> None:
    done = _run(tmp_path, *args)
    output = done.stdout + done.stderr
    assert "ModuleNotFoundError" not in output, output
    assert REACHED in output, output


@pytest.mark.parametrize("args", [["--check"], ["--check", "--json"]])
def test_check_answers_without_the_dependencies(tmp_path: Path, args: list[str]) -> None:
    done = _run(tmp_path, *args, root=REPO)  # a check writes nothing; the checkout has the whole vault structure
    output = done.stdout + done.stderr
    assert "Traceback" not in output and "ModuleNotFoundError" not in output, output
    assert done.returncode == 0, output


def test_the_shell_launchers_start_no_python_but_the_bootstrap() -> None:
    """`install.sh` and `install.ps1` find an interpreter and hand over: the tests above cover all they run."""
    for name in ("install.sh", "install.ps1"):
        text = (REPO / name).read_text(encoding="utf-8")
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        assert "bootstrap.py" in code
        assert code.count(".py") == code.count("bootstrap.py"), name
        assert " -m " not in code, name
