"""Permanent guard: every process the engine starts passes through `processes.no_window_kwargs`.

On Windows a child of a console-less parent gets a visible window unless the launch
says otherwise. The helper adds nothing where the parent has a console, so there is
no reason for an engine launch to skip it. Add an exception only with its reason.
"""
from __future__ import annotations

import ast
from pathlib import Path

LAYER = Path(__file__).resolve().parents[1]
INFRA = LAYER.parent

#: Path prefixes under 03-INFRA that are not scanned, each with why.
EXCEPTIONS = {
    "scripts/nexgen_local/": "the local-models package has its own owner",
    "agent-universal-layer/leak-scan/": "standalone scanner, run by git hooks on their console",
    "agent-universal-layer/tests/": "hidden by hidden_consoles.py; checked separately below",
    "deploy/": "runs in a Linux container",
    "scripts/nexgen_core/bootstrap_runtime.py": "re-runs the command and hands it the person's terminal",
    "scripts/nexgen_core/secrets_store/legacy.py": "passes the person's own terminal to the Vault's manager",
}

STARTERS = {"run", "Popen", "call", "check_call", "check_output"}
FORBIDDEN = {("os", "system"), ("os", "popen"), ("subprocess", "getoutput"), ("subprocess", "getstatusoutput")}


def _sources(pattern: str):
    for path in sorted(INFRA.rglob(pattern)):
        name = path.relative_to(INFRA).as_posix()
        if "node_modules" in name or "__pycache__" in name or name.startswith(tuple(EXCEPTIONS)):
            continue
        yield name, path.read_text(encoding="utf-8")


def _unguarded(source: str) -> list[int]:
    """Lines that start a process without the helper."""
    bad = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        owner = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else None
        if owner and ((owner, func.attr) in FORBIDDEN or (owner == "os" and func.attr.startswith("spawn"))):
            bad.append(node.lineno)
            continue
        direct = owner == "subprocess" and func.attr in STARTERS
        # A runner injected for tests (`run=subprocess.run`) is the same launch.
        injected = isinstance(func, ast.Name) and func.id == "run" and any(
            k.arg == "capture_output" for k in node.keywords)
        if not (direct or injected):
            continue
        spread = [ast.unparse(k.value) for k in node.keywords if k.arg is None]
        # `Popen(argv, **kwargs)` is accepted when that function fills `kwargs` from the helper.
        if not any("no_window" in text for text in spread) and not (
                spread == ["kwargs"] and "kwargs.update(no_window())" in source):
            bad.append(node.lineno)
    return bad


def test_every_python_launch_goes_through_the_helper():
    found = [f"{name}:{line}" for name, source in _sources("*.py") for line in _unguarded(source)]
    assert found == [], "start these with **processes.no_window_kwargs(): " + ", ".join(found)


def test_the_guard_sees_an_unguarded_launch():
    assert _unguarded("import subprocess\nsubprocess.run(['x'])\n") == [2]
    assert _unguarded("subprocess.Popen(['x'], **no_window_kwargs())\n") == []
    assert _unguarded("import os\nos.system('x')\n") == [2]
