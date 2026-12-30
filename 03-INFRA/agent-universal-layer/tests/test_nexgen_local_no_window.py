"""A model server started in the background never shows a console window, not even for a moment.

The owner's rule for every terminal NeXgen opens. Proved on how the process is asked to start, without
starting one: a test that checks windows by opening processes can itself put one on the screen.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import processes  # noqa: E402
from nexgen_local import gate, model_slot  # noqa: E402
from nexgen_local.models_config import ModelSpec  # noqa: E402

NO_WINDOW, NEW_GROUP, DETACHED, NEW_CONSOLE = 0x08000000, 0x00000200, 0x00000008, 0x00000010


def test_a_server_started_in_the_background_shows_no_console_window(tmp_path, monkeypatch):
    flags = processes.detached_kwargs(True)["creationflags"]
    assert flags & NO_WINDOW and flags & NEW_GROUP and not flags & (DETACHED | NEW_CONSOLE)

    asked: dict = {}
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(subprocess, "Popen", lambda argv, **kwargs: asked.update(kwargs))
    model_slot._spawn(ModelSpec("quiet", ("llama-server",), None, "http://127.0.0.1:1/health", "local/quiet", "", 5))
    expected = processes.detached_kwargs()
    assert asked.get("creationflags") == expected.get("creationflags")
    assert asked.get("start_new_session") == expected.get("start_new_session")
    assert asked["stdin"] == subprocess.DEVNULL and not asked.get("shell")  # no prompt to wait on, no shell window


def test_gate_start_uses_the_shared_detached_process_rule(tmp_path, monkeypatch):
    expected = {"creationflags": NO_WINDOW | NEW_GROUP, "sentinel": object()}
    asked: dict = {}
    monkeypatch.setattr(gate.slot_state, "directory", lambda: tmp_path)
    monkeypatch.setattr(gate, "detached_kwargs", lambda: expected)
    monkeypatch.setattr(gate.subprocess, "Popen", lambda argv, **kwargs: asked.update(kwargs) or expected["sentinel"])

    assert gate._spawn() is expected["sentinel"]
    assert asked["creationflags"] == NO_WINDOW | NEW_GROUP
    assert asked["stdin"] == subprocess.DEVNULL and not asked.get("shell")


def test_engine_has_no_detached_process_console_launches():
    engine = SCRIPTS_DIR.parent
    allowed = {"scripts/nexgen_core/processes.py": "`DETACHED_PROCESS`) each console program below it opens a visible one",
               # the gate that refuses new ones has to name what it looks for
               "scripts/nexgen_core/discipline/consoleless.py": 'PYTHON_FLAG = "DETACHED_PROCESS"'}
    found = []
    for path in engine.rglob("*.py"):
        if "tests" in path.parts:
            continue
        relative = path.relative_to(engine).as_posix()
        for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            mentions = "DETACHED_PROCESS" in line or "0x00000008" in line.lower()
            if not mentions:
                continue
            if relative in allowed and allowed[relative] in line:
                continue
            found.append(f"{relative}:{line_number}")
    assert found == [], "remove DETACHED_PROCESS launches or explain an allowed case: " + ", ".join(found)
