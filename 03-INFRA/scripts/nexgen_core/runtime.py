"""The Python environment the engine's own commands run under.

The launchers used to start whatever `python3` was first on PATH. That interpreter
has PyYAML, which is all the guard needs, and none of the libraries the rest of
the engine declares as core, such as `mcp` for the servers. So on a machine where nobody
had installed them by hand the `drive` server came up with no tools, and nothing said why.

Now the engine provisions its own environment, outside every git tree (the updater
refuses a dirty checkout and counts untracked files), from the dependency list in
`pyproject.toml` (one list, not a second one that could drift). The launchers use it
once it is there and fall back to any suitable Python until then, so the recovery
path (the guard, the doctor) still needs nothing but PyYAML.

An engine installed as a package has no checkout to provision from and does not
need one: its own environment already carries the dependencies, and `check` says
so if it does not.

`uv` does the building when it is on PATH: `uv venv` creates the environment and
`uv pip install` fills it, which retires the venv call, the pip bootstrap and the
five pip flags. uv is not on every machine, so the pip path below is still the
fallback and is still the only mechanism on a machine without it.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.errors import NexgenError
from nexgen_core.files import atomic_write_text
from nexgen_core.processes import no_window_kwargs

#: Importable module -> the distribution that provides it. The first column is
#: what is checked, the second what a person is told to install.
ESSENTIAL_IMPORTS: Mapping[str, str] = {
    "yaml": "PyYAML",
    "mcp": "mcp",
    "filelock": "filelock",
    "tomlkit": "tomlkit",
    "anyio": "anyio",
    "pydantic": "pydantic",
}

#: Present only when the environment was provisioned and verified. The launchers
#: test for this file, so they never have to start an interpreter to decide.
STAMP_NAME = ".provisioned"
PIP_TIMEOUT_SECONDS = 900.0
STEP_TIMEOUT_SECONDS = 120.0

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


class RuntimeProvisionError(NexgenError):
    """The engine's environment could not be created, filled or verified."""


@dataclass(frozen=True)
class RuntimeResult:
    changed: bool
    detail: str


def runtime_python(runtime_dir: Path) -> Path:
    if sys.platform == "win32":
        return runtime_dir / "Scripts" / "python.exe"
    return runtime_dir / "bin" / "python"


def uv_executable() -> str | None:
    """The `uv` on PATH, or None. uv is optional: the pip path is the fallback, not a second option."""
    return shutil.which("uv")


def missing_imports(modules: Sequence[str] | None = None) -> list[str]:
    """The essential modules the *running* interpreter cannot import."""
    missing: list[str] = []
    for module in modules or ESSENTIAL_IMPORTS:
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):  # a missing parent package raises for a dotted name
            found = False
        if not found:
            missing.append(module)
    return missing


def declared_dependencies(engine_clone: Path) -> list[str]:
    """The `[project] dependencies` of the checkout, which is the only list there is."""
    pyproject = engine_clone / "pyproject.toml"
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        deps = data["project"]["dependencies"]
    except (OSError, ValueError, KeyError) as exc:
        raise RuntimeProvisionError(f"cannot read the engine's dependency list from {pyproject}: {exc}") from exc
    if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
        raise RuntimeProvisionError(f"{pyproject}: [project] dependencies is not a list of strings")
    return list(deps)


def fingerprint(dependencies: Sequence[str]) -> str:
    """What the environment was built from: the dependencies and the interpreter's minor version."""
    text = "\n".join(sorted(dependencies)) + f"\npython={sys.version_info.major}.{sys.version_info.minor}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _read_stamp(runtime_dir: Path) -> dict:
    try:
        data = json.loads((runtime_dir / STAMP_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def is_current(runtime_dir: Path, dependencies: Sequence[str]) -> bool:
    """Provisioned from these dependencies, and its interpreter is still there."""
    return (
        runtime_python(runtime_dir).exists()
        and _read_stamp(runtime_dir).get("fingerprint") == fingerprint(dependencies)
    )


def _tail(proc: subprocess.CompletedProcess[str]) -> str:
    text = (proc.stderr or proc.stdout or "").strip().splitlines()
    return " | ".join(text[-3:])[:400] if text else "no output"


def _venv_remedy() -> str:
    """Platform-specific guidance when Python's venv or pip module is missing or unusable."""
    if sys.platform == "win32":
        return (
            "Check that Python includes venv and pip (install from python.org or "
            "'winget install Python.Python.3.12'), or install uv."
        )
    if sys.platform == "darwin":
        return "Reinstall Python with venv and pip support (for example 'brew install python'), or install uv."
    return (
        "On Debian or Ubuntu this usually means the python3-venv package is not installed "
        "('sudo apt install python3-venv', or "
        f"'python{sys.version_info.major}.{sys.version_info.minor}-venv')."
    )


def _bootstrap_pip(python: Path, runtime_dir: Path, run: Runner) -> None:
    """Gives an environment built without pip one, or names the package that provides it.

    Ubuntu 24.04 ships `python3` without `ensurepip` unless `python3-venv` is
    installed. A venv created before that package was there exists and runs, and
    every later alignment then failed with "No module named pip": the environment
    was there, so nothing rebuilt it, and nothing said why.
    """
    bootstrapped = run(
        [str(python), "-m", "ensurepip", "--upgrade"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_SECONDS, check=False,
        **no_window_kwargs(),
    )
    if bootstrapped.returncode != 0:
        raise RuntimeProvisionError(
            f"the engine environment at {runtime_dir} has no pip and could not install one ({_tail(bootstrapped)}). "
            f"{_venv_remedy()} Delete {runtime_dir} and rerun 'nexgen runtime ensure'."
        )


def _has_pip(python: Path, run: Runner) -> bool:
    """Whether this interpreter can run pip at all: asked of it, never assumed."""
    probe = run(
        [str(python), "-m", "pip", "--version"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_SECONDS, check=False,
        **no_window_kwargs(),
    )
    return probe.returncode == 0


def verify(python: Path, *, run: Runner = subprocess.run) -> list[str]:
    """The essential modules `python` cannot import (asked of that interpreter, not of this one)."""
    code = (
        "import importlib.util as u\n"
        f"mods = {list(ESSENTIAL_IMPORTS)!r}\n"
        "def has(m):\n"
        "    try:\n        return u.find_spec(m) is not None\n"
        "    except (ImportError, ValueError):\n        return False\n"
        "print(','.join(m for m in mods if not has(m)))\n"
    )
    proc = run([str(python), "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_SECONDS, check=False, **no_window_kwargs())
    if proc.returncode != 0:
        raise RuntimeProvisionError(f"the provisioned interpreter does not run: {_tail(proc)}")
    return [m for m in proc.stdout.strip().split(",") if m]


def _create_environment(uv: str | None, base_python: str | None, runtime_dir: Path) -> list[str]:
    """The command that creates the environment: `uv venv` when uv is there, `python -m venv` otherwise.

    `--no-config` and `--no-project` keep a `pyproject.toml` in the current directory from
    changing what uv resolves, and `--no-python-downloads` keeps it from fetching an
    interpreter: the credit for choosing a Python belongs to the installer, not to this run.
    """
    interpreter = base_python or sys.executable
    if uv:
        return [uv, "venv", "--no-config", "--no-project", "--no-python-downloads",
                "--python", interpreter, "--clear", str(runtime_dir)]
    return [interpreter, "-m", "venv", "--clear", str(runtime_dir)]


def _install_dependencies(uv: str | None, python: Path, dependencies: Sequence[str]) -> list[str]:
    """The command that installs the declared list into the provisioned environment."""
    if uv:
        # uv retries and resolves on its own: there is no timeout or retry flag to pass.
        return [uv, "pip", "install", "--no-config", "--no-progress", "--no-python-downloads",
                "--python", str(python), *dependencies]
    return [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--timeout", "30", "--retries", "2",
            *dependencies]


def _creation_failure(uv: str | None, base_python: str | None, tail: str) -> str:
    """What to say when the environment could not be created: the cause, then the fix for *this* mechanism."""
    if uv is None:
        remedy = _venv_remedy()
    else:
        interpreter = base_python or sys.executable
        remedy = (f"uv could not use {interpreter} as the interpreter for it. "
                  "Remove uv from PATH to build it with python -m venv instead.")
    return f"could not create the engine environment ({tail}). {remedy}"


def _create_runtime(uv: str | None, base_python: str | None, runtime_dir: Path, *,
                    run: Runner, log: Callable[[str], None]) -> None:
    """Makes the empty environment, with uv when there is one."""
    runtime_dir.parent.mkdir(parents=True, exist_ok=True)
    log(f"runtime: creating {runtime_dir}" + (" with uv" if uv else ""))
    try:
        made = run(_create_environment(uv, base_python, runtime_dir),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=STEP_TIMEOUT_SECONDS, check=False, **no_window_kwargs())
    except OSError as exc:
        raise RuntimeProvisionError(_creation_failure(uv, base_python, str(exc))) from exc
    if made.returncode != 0:
        raise RuntimeProvisionError(_creation_failure(uv, base_python, _tail(made)))


def ensure_runtime(
    runtime_dir: Path,
    engine_clone: Path,
    *,
    base_python: str | None = None,
    run: Runner = subprocess.run,
    log: Callable[[str], None] = print,
) -> RuntimeResult:
    """Creates or repairs the engine's environment. Idempotent: current means untouched.

    Raises RuntimeProvisionError with the cause and what to do about it; never
    leaves a stamp behind unless the imports were verified in the new environment.
    """
    dependencies = declared_dependencies(engine_clone)
    python = runtime_python(runtime_dir)
    if is_current(runtime_dir, dependencies) and not verify(python, run=run):
        return RuntimeResult(False, "already provisioned")

    uv = uv_executable()
    # No stamp: a build or a removal was cut, and pip would call a package installed whose files are gone.
    cut = not (runtime_dir / STAMP_NAME).is_file() and not Path(sys.prefix).is_relative_to(runtime_dir)
    if cut or not python.exists():
        _create_runtime(uv, base_python, runtime_dir, run=run, log=log)
    # A stamp from an older provisioning must not vouch for a half-rebuilt environment.
    (runtime_dir / STAMP_NAME).unlink(missing_ok=True)

    # uv brings its own installer, so a venv it made without pip is complete, not broken.
    if uv is None and not _has_pip(python, run):
        _bootstrap_pip(python, runtime_dir, run)

    log(f"runtime: installing {len(dependencies)} dependencies")
    # The installer runs inside the environment it fills: a pip that resolves its cache
    # to a relative path writes it into the working directory, and the caller's directory
    # is the engine checkout or the Vault, whose next update refuses an untracked folder.
    installed = run(
        _install_dependencies(uv, python, dependencies),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PIP_TIMEOUT_SECONDS, check=False,
        cwd=str(runtime_dir),
        **no_window_kwargs(),
    )
    if installed.returncode != 0:
        escape = " Remove uv from PATH to install them with pip instead." if uv else ""
        raise RuntimeProvisionError(
            f"{'uv' if uv else 'pip'} could not install the engine's dependencies ({_tail(installed)}). "
            f"Check the network and rerun 'nexgen runtime ensure'.{escape}"
        )
    still_missing = verify(python, run=run)
    if still_missing:
        raise RuntimeProvisionError(
            "the engine environment was built but cannot import: " + ", ".join(still_missing)
        )
    atomic_write_text(
        runtime_dir / STAMP_NAME,
        json.dumps({"fingerprint": fingerprint(dependencies), "dependencies": sorted(dependencies),
                    "python": sys.version.split()[0], "at": time.time()}, indent=2) + "\n",
    )
    return RuntimeResult(True, f"provisioned with {len(dependencies)} dependencies")
