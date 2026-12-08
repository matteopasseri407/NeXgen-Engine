"""The HTTP bridge ends with its client: when its input closes, or when it is told to stop.

The real bridge, started hidden, with a stand-in for npm that never leaves by itself and starts a
child of its own, as npm starts mcp-remote. All three share the bridge's output, so that output
ending is the proof that none of them is left. Nothing is downloaded or reached.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from nexgen_core.processes import no_window_kwargs

BRIDGE = Path(__file__).resolve().parents[1] / "mcp" / "mcp-http-bridge.mjs"
NODE = shutil.which("node") or "node"
STUBBORN = "for (const s of ['SIGTERM','SIGHUP','SIGINT']) process.on(s, () => {}); setTimeout(() => {}, 60000);"
FAKE_NPM = f"""
const {{ spawn }} = require('node:child_process');
spawn(process.execPath, ['-e', {STUBBORN!r}], {{ stdio: 'inherit', windowsHide: true }});
{STUBBORN}
process.stdout.write('ready\\n');
"""


def _start(tmp_path: Path) -> subprocess.Popen:
    fake = tmp_path / "fake-npm-cli.js"
    fake.write_text(FAKE_NPM, encoding="utf-8")
    env = {**os.environ, "npm_execpath": str(fake), "FAKE_BRIDGE_TOKEN": "not-a-secret"}
    process = subprocess.Popen(
        [NODE, str(BRIDGE), "http://127.0.0.1:9/mcp", "FAKE_BRIDGE_TOKEN", "mcp-remote@0.1.38"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, **no_window_kwargs(),
    )
    assert process.stdout.readline().strip() == b"ready"
    return process


def test_closing_the_input_ends_the_bridge_and_its_children(tmp_path):
    process = _start(tmp_path)
    try:
        process.communicate(timeout=20)  # closes the input, then waits for the output to end
    finally:
        process.kill()
    assert process.returncode == 0


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM to deliver to another process")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP", "SIGINT"])
def test_a_stop_signal_ends_the_bridge_and_its_children(tmp_path, name):
    process = _start(tmp_path)
    try:
        process.send_signal(getattr(signal, name))
        process.wait(timeout=20)
        assert process.stdout.read() == b""  # ends only when every child is gone
    finally:
        process.kill()
