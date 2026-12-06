"""Spawned children must not flash a console on Windows.

A console child of a process without its own console (the OpenCode
desktop app, MCP gateways, scheduled tasks) otherwise gets a visible
window that steals focus on every spawn: once per agent tool call
through the guardrail consults and the lazy MCP servers. The same is true
of a *detached* child, which has no console to inherit either.

These tests never fake the platform: flipping ``os.name`` process-wide
changes the ``pathlib`` flavour for everything built meanwhile
(``PosixPath`` on a Windows runner), which poisons pytest's own path
handling. The Windows-only behavior is asserted on Windows and skipped
elsewhere; the rule itself is proved on every platform by replacing the
module's own ``os`` reference, as `test_nexgen_no_window`'s sibling
tests do.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
COUNCIL_DIR = Path(__file__).resolve().parents[1] / "council"
if str(COUNCIL_DIR) not in sys.path:
    sys.path.insert(0, str(COUNCIL_DIR))

from nexgen_core import mcp_check, scheduler  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402

windows_only = pytest.mark.skipif(os.name != "nt", reason="hidden consoles are a Windows behavior")


def test_no_window_kwargs_match_the_platform():
    kwargs = no_window_kwargs()
    if os.name == "nt":
        assert kwargs.get("creationflags", 0) & 0x08000000
        assert "startupinfo" in kwargs
    else:
        assert kwargs == {}


@windows_only
def test_scheduler_external_calls_stay_windowless(monkeypatch):
    captured: dict = {}

    def fake_run(argv, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(scheduler.subprocess, "run", fake_run)
    scheduler._run_external(["schtasks.exe", "/Query", "/TN", "synthetic"], timeout=1)
    assert captured.get("creationflags", 0) & 0x08000000
    assert "startupinfo" in captured


@windows_only
def test_mcp_check_session_stays_windowless(monkeypatch):
    """The child is spawned through the official SDK client, which is where the flags live.

    `nexgen_core.mcp_check` no longer calls `Popen`: `StdioSession` hands the command to
    the SDK's stdio client, and that client's Windows spawn always sets
    `CREATE_NO_WINDOW` (`mcp/os/win32/utilities.py`). Patching the SDK's one spawn seam
    is therefore what proves the session still starts windowless children.
    """
    from mcp.client import stdio as sdk_stdio

    captured: dict = {}

    async def _spy(*, command, args, env, errlog, cwd):
        captured.update({"command": command, "args": args, "cwd": str(cwd)})
        raise OSError("synthetic: this test never starts a process")

    monkeypatch.setattr(sdk_stdio, "_create_platform_compatible_process", _spy)
    session = mcp_check._Session(["synthetic-runner", "--flag"], {}, None)
    try:
        with pytest.raises(OSError, match="synthetic"):
            session.handshake(10)
    finally:
        session.close()
    assert captured["command"] == "synthetic-runner"
    assert captured["args"] == ["--flag"]


@windows_only
def test_lazy_server_spawn_stays_windowless(monkeypatch):
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "mcp" / "lazy-mcp.py"
    spec = importlib.util.spec_from_file_location("mcp_no_window_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    captured: dict = {}

    class _FakeProc:
        def __init__(self, argv, **kwargs):
            captured.update(kwargs)
            self.pid = 1
            self.stderr = io.BytesIO(b"")

        def poll(self):
            return None

    monkeypatch.setattr(module.subprocess, "Popen", _FakeProc)
    handle = module._ServerHandle("synthetic", {"command": sys.executable, "args": ["-c", "pass"]})
    try:
        handle._start_stdio()
    finally:
        handle.proc = None
    assert captured.get("creationflags", 0) & 0x08000000
    assert "startupinfo" in captured


@windows_only
def test_council_seat_spawn_stays_windowless(monkeypatch, tmp_path):
    import seat_process
    from seat_process import SeatInvocation, run_seat

    script = tmp_path / "provider.py"
    script.write_text("print('VERDICT: APPROVE')\n", encoding="utf-8")
    env = {key: value for key, value in os.environ.items()
           if key in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}}
    env["PYTHONUTF8"] = "1"
    invocation = SeatInvocation([sys.executable, "-u", str(script)], "", None, None, env, tmp_path)
    monkeypatch.setattr(seat_process, "_build_seat_command", lambda *args: invocation)
    real_popen = seat_process.subprocess.Popen
    captured: dict = {}

    def spy(argv, **kwargs):
        captured.update(kwargs)
        return real_popen(argv, **kwargs)

    monkeypatch.setattr(seat_process.subprocess, "Popen", spy)
    answer, _ = run_seat({"cli": "ollama", "model": "offline-test"}, "", tmp_path, 30)
    assert "VERDICT: APPROVE" in answer
    assert captured.get("creationflags", 0) & 0x08000000
    assert "startupinfo" in captured


@windows_only
def test_a_windows_shim_is_invoked_through_cmd(tmp_path, monkeypatch):
    """MUST-18: un .cmd (npx, codex) non è eseguibile lanciato nudo; l'helper
    lo passa a cmd.exe /d /s /c, che è l'unico modo perché parta. Un comando
    che non è uno shim resta invece quello che il chiamante ha chiesto."""
    from nexgen_core import processes
    from nexgen_core.processes import windows_command_argv

    shim = tmp_path / "fakecodex.cmd"
    shim.write_text("@echo off\r\n", encoding="utf-8")
    monkeypatch.setattr(processes.shutil, "which", lambda name: str(tmp_path / name))
    resolved = windows_command_argv([str(shim), "exec", "prompt"])
    assert resolved[:4] == ["cmd.exe", "/d", "/s", "/c"]
    assert resolved[4].casefold().endswith(".cmd")
    assert resolved[5:] == ["exec", "prompt"]

    # Un eseguibile normale parte anche per nome: risolverlo cambierebbe
    # l'argv che il chiamante vede senza aggiungere nulla.
    assert windows_command_argv(["runner", "exec"]) == ["runner", "exec"]

    plain = windows_command_argv([sys.executable, "-c", "pass"])
    assert plain == [sys.executable, "-c", "pass"]


def test_a_windows_shim_is_wrapped_and_a_plain_command_is_not(tmp_path, monkeypatch):
    """La stessa regola, provata su ogni piattaforma: si sostituisce solo il
    nome che l'helper legge dentro `nexgen_core.processes` (il modulo os vero
    resta intatto, come vuole l'intestazione di questo file). Un .cmd che non e'
    di npm passa da cmd.exe, un comando normale resta quello che il chiamante ha
    chiesto, cosi' la prova del fix vale anche nella CI Linux, dove i test
    Windows-only vengono saltati. Gli shim di npm hanno la loro prova in
    test_nexgen_npm_shims.py: partono come node piu' la loro voce, mai da qui."""
    from types import SimpleNamespace

    from nexgen_core import processes

    monkeypatch.setattr(processes, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(
        processes.shutil, "which",
        lambda name: str(tmp_path / f"{name}.cmd") if name == "codex" else str(tmp_path / name),
    )

    wrapped = processes.windows_command_argv(["codex", "exec"])
    assert wrapped[:4] == ["cmd.exe", "/d", "/s", "/c"]
    assert wrapped[4] == str(tmp_path / "codex.cmd")
    assert wrapped[5:] == ["exec"]

    assert processes.windows_command_argv(["runner", "exec"]) == ["runner", "exec"]


#: The Node wrappers this engine starts as an MCP server, and the two ways they can start a
#: child: `spawnSync`, whose output is captured, and `spawn` with the wrapper's own stdio
#: handed over.
MCP_DIR = Path(__file__).resolve().parents[1] / "mcp"
MCP_WRAPPERS = ("mcp-http-bridge.mjs", "playwright-human-safe.mjs")
NODE_SPAWN = re.compile(r"\b(?:spawn|spawnSync)\(")


def _node_calls(source: str, name: str) -> list[str]:
    """The argument text of every `name(...)` call in a Node module."""
    calls: list[str] = []
    for match in re.finditer(rf"\b{name}\(", source):
        depth = 0
        for index in range(match.end() - 1, len(source)):
            if source[index] == "(":
                depth += 1
            elif source[index] == ")":
                depth -= 1
                if depth == 0:
                    calls.append(source[match.end() - 1:index + 1])
                    break
    return calls


def _spawn_is_windowless(source: str, call: str) -> bool:
    """Whether this call hides the child's console: inline, or in the options it names."""
    if "windowsHide" in call:
        return True
    options = call[1:-1].rsplit(",", 1)[-1].strip()
    if not options.isidentifier():
        return False
    declaration = re.compile(rf"(?:const|let|var)\s+{re.escape(options)}\s*=\s*\{{[^{{}}]*windowsHide")
    return declaration.search(source) is not None


@pytest.mark.parametrize("name", MCP_WRAPPERS)
def test_the_flag_is_carried_only_where_it_takes_effect(name):
    """`windowsHide` hides a console window, and only for a child whose stdio is not inherited.

    Measured on this machine: a Node child with `stdio: 'inherit'` keeps the console it was
    handed whatever the flag says, while a child with piped stdio and the flag gets a
    windowless console of its own. So the flag belongs on the npm calls that capture their
    output (`spawnSync`), and does not belong on the child whose stdio this wrapper forwards:
    there it is a placebo that reads like a fix. The MCP client gives these wrappers pipes,
    so a child that inherited from them has no console to show anyway.

    Left as a limit rather than a change: `mcp-http-bridge.mjs` only ever starts a child with
    inherited stdio, so it carries no flag. Hiding that child would mean taking its stdio
    away from the MCP protocol stream, which is not this unit's to change.
    """
    source = (MCP_DIR / name).read_text(encoding="utf-8")
    captured = _node_calls(source, "spawnSync")
    inherited = [call for call in _node_calls(source, "spawn") if "stdio: 'inherit'" in call]
    assert captured or inherited, f"{name} is expected to start at least one child"
    missing = [call for call in captured if not _spawn_is_windowless(source, call)]
    assert not missing, f"{name} captures a child's output without hiding its console: {missing}"
    placebo = [call for call in inherited if "windowsHide" in call]
    assert not placebo, f"{name} carries windowsHide on inherited stdio, where it does nothing: {placebo}"


#: The bridge's own pin, and the bearer variable it reads the token from.
BRIDGE = MCP_DIR / "mcp-http-bridge.mjs"
BRIDGE_PIN = "mcp-remote@0.1.38"
BRIDGE_TOKEN_ENV = "NEXGEN_MCP_AUTH_HEADER_TOKEN"

#: The window of the console this process is on, and the processes attached to that console.
CONSOLE_SHAPE = """\
import ctypes, pathlib, sys
kernel32 = ctypes.windll.kernel32
buffer = (ctypes.c_uint * 16)()
count = kernel32.GetConsoleProcessList(buffer, 16)
pids = [int(buffer[index]) for index in range(max(0, min(int(count), 16)))]
pathlib.Path(sys.argv[1]).write_text(
    f"{int(kernel32.GetConsoleWindow())} " + " ".join(str(pid) for pid in pids), encoding='utf-8')
"""


def _console_shape(path: Path) -> tuple[int, list[int]]:
    """The window a report saw, and the processes attached to the console it is on."""
    parts = [int(part) for part in path.read_text(encoding="utf-8").split()]
    return parts[0], parts[1:]


#: The stand-in npm the bridge is pointed at: says it ran, and starts no real package.
STUB_NPM = """\
const { writeFileSync } = require('node:fs');
writeFileSync(process.env.NEXGEN_TEST_REPORT, process.argv.slice(2).join(' '));
"""


@windows_only
def test_the_flags_really_give_a_child_a_windowless_console(tmp_path):
    """The measured behavior behind `no_window_kwargs`, not only the flags it passes.

    The reporter writes down the window of its own console and which processes are attached
    to that console. Started plainly it joins this session's console, so this test process is
    among them; started with the flags it has no window and this process is not there, which
    is what every engine call site asks for. The reporter is a pure-stdlib script and runs on
    `sys._base_executable` where there is one: a venv's `python.exe` is a launcher that hands
    the work to another interpreter, and that extra process lands on the same console, so
    counting processes would measure the launcher instead of the flag. A session with no
    console at all cannot show the difference, and then the plain half is not asserted.
    """
    reporter = tmp_path / "reporter.py"
    reporter.write_text(CONSOLE_SHAPE, encoding="utf-8")
    interpreter = getattr(sys, "_base_executable", None) or sys.executable
    inherited = tmp_path / "inherited.txt"
    hidden = tmp_path / "hidden.txt"

    plain = subprocess.run([interpreter, str(reporter), str(inherited)], check=False,
                           capture_output=True, text=True, timeout=60)
    flagged = subprocess.run([interpreter, str(reporter), str(hidden)], check=False,
                             capture_output=True, text=True, timeout=60, **no_window_kwargs())

    assert plain.returncode == 0 and flagged.returncode == 0
    window, pids = _console_shape(hidden)
    assert window == 0, "a console window was created for the child"
    assert os.getpid() not in pids, "the child is still attached to this process's console"
    _, inherited_pids = _console_shape(inherited)
    if os.getpid() in inherited_pids:
        # The control: without the flags the child does join this console, so the absence
        # above is the flag's doing and not a session that never had a console.
        assert os.getpid() not in pids


@windows_only
def test_the_bridge_still_starts_its_child_unchanged(tmp_path):
    """A real launch through the wrapper itself, with no package and no network.

    The wrapper is untouched by this unit on purpose: it only starts a child with its own
    stdio, where a console flag does nothing. This smoke is what says leaving it alone was a
    decision and not an oversight: `npm_execpath` points at a stand-in npm, the child writes
    down the arguments it was given, and the bridge's shim only listens on loopback.
    """
    node = shutil.which("node")
    if node is None:
        pytest.skip("the wrapper is a Node module, and this machine has no node on PATH")
    npm_cli = tmp_path / "npm-cli.js"
    npm_cli.write_text(STUB_NPM, encoding="utf-8")
    reached = tmp_path / "reached.txt"
    env = {
        **os.environ,
        "npm_execpath": str(npm_cli),
        "NEXGEN_TEST_REPORT": str(reached),
        BRIDGE_TOKEN_ENV: "synthetic-token",
    }

    done = subprocess.run(
        [node, str(BRIDGE), "https://example.invalid/mcp", BRIDGE_TOKEN_ENV, BRIDGE_PIN],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=env,
    )

    assert done.returncode == 0, done.stderr
    assert "--package=mcp-remote@0.1.38" in reached.read_text(encoding="utf-8")


@windows_only
def test_the_hourly_groom_job_stays_windowless(monkeypatch):
    """The gateway runs `nexgen openclaw groom` from a job nobody is watching.

    Every OpenClaw CLI call in that run goes through `sessions_groom._run`, the one call
    site in the subsystem that did not pass the flags its siblings already pass
    (`node_cli`, `automations`, `align_window`).
    """
    from types import SimpleNamespace

    from nexgen_core import processes
    from nexgen_core.openclaw import sessions_groom

    captured: dict = {}

    def fake_run(argv, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, "{}", "")

    monkeypatch.setattr(processes, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(sessions_groom.subprocess, "run", fake_run)

    sessions_groom._run(["openclaw", "sessions", "list"], 30)

    assert captured.get("creationflags", 0) & 0x08000000
    assert "startupinfo" in captured


@windows_only
def test_the_heartbeat_checkout_probe_stays_windowless(tmp_path, monkeypatch):
    """The beat is installed as a hidden scheduled task: a console here is nobody's window."""
    from types import SimpleNamespace

    from nexgen_core import beat, processes

    captured: dict = {}
    refreshed: list[str] = []

    def fake_run(argv, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, f"{tmp_path}\n", "")

    monkeypatch.setattr(processes, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(beat.subprocess, "run", fake_run)
    monkeypatch.setattr("nexgen_core.tools.update_notifier.refresh_update_cache", refreshed.append)

    assert beat.refresh_update_cache_from_checkout(tmp_path) is True
    assert captured.get("creationflags", 0) & 0x08000000
    assert "startupinfo" in captured
    assert refreshed == [str(tmp_path)]


@windows_only
def test_the_flags_do_not_break_a_nested_batch_or_powershell_launch():
    """A flag that stops a working launch is worse than the window it hides.

    Both interpreters are console programs that start other programs: a batch file and a
    PowerShell command must still run, and answer, under `no_window_kwargs`.
    """
    batch = subprocess.run(
        ["cmd.exe", "/d", "/s", "/c", "echo nested-ok"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60, **no_window_kwargs(),
    )
    assert batch.returncode == 0 and "nested-ok" in batch.stdout

    shell = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Write-Output nested-ok"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120, **no_window_kwargs(),
    )
    assert shell.returncode == 0 and "nested-ok" in shell.stdout
