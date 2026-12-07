"""`nexgen local status|use|stop`: one local model at a time on this machine.

The "models" here are tiny scripts that open a local port; nothing real is started. Every test runs
against a throwaway home, a throwaway declaration file and ports the operating system hands out.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_local import cli, model_slot, slot_state  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    """The assertions read the English text, whatever language the machine speaks."""
    i18n.set_language("en")
    yield
    i18n.set_language(None)

FAKE_SERVER = '''
import http.server, sys, threading
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.end_headers(); self.wfile.write(b"bye")
            threading.Thread(target=self.server.shutdown).start()
            return
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
'''
QUIT_SCRIPT = '''
import sys, urllib.request
urllib.request.urlopen("http://127.0.0.1:%s/quit" % sys.argv[1], timeout=5).read()
'''
CRASH_SCRIPT = 'import sys; print("boom: out of memory"); sys.stderr.write("last words\\n"); sys.exit(3)'
HANG_SCRIPT = "import time; time.sleep(60)"


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=1) as reply:
            return reply.status == 200
    except OSError:
        return False


class Box:
    """A throwaway machine: its home, its declaration file and its fake models."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.file = tmp_path / "local-models.yaml"
        monkeypatch.setenv("NEXGEN_HOME", str(self.home))
        monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(self.file))
        (tmp_path / "fake.py").write_text(FAKE_SERVER, encoding="utf-8")
        (tmp_path / "quit.py").write_text(QUIT_SCRIPT, encoding="utf-8")
        (tmp_path / "crash.py").write_text(CRASH_SCRIPT, encoding="utf-8")
        (tmp_path / "hang.py").write_text(HANG_SCRIPT, encoding="utf-8")
        self.ports = {"alpha": _free_port(), "beta": _free_port()}

    def entry(self, name: str, *, script: str = "fake.py", stop: bool = False, extra: str = "") -> str:
        port = self.ports[name]
        py = json.dumps(sys.executable)
        lines = [
            f"  - name: {name}",
            f"    start: [{py}, {json.dumps(str(self.tmp / script))}, \"{port}\"]",
            f"    health: http://127.0.0.1:{port}/v1/models",
            f"    opencode_model: local/{name}",
        ]
        if stop:
            lines.append(f"    stop: [{py}, {json.dumps(str(self.tmp / 'quit.py'))}, \"{port}\"]")
        return "\n".join(lines) + "\n" + extra

    def declare(self, *entries: str) -> None:
        self.file.write_text("models:\n" + "".join(entries), encoding="utf-8")

    def run(self, capsys, *argv: str) -> tuple[int, dict]:
        capsys.readouterr()
        code = cli.main(list(argv) + ["--json"])
        out = capsys.readouterr().out
        return code, json.loads(out)

    def state_dir(self) -> Path:
        return self.home / ".local/state/nexgen/local-lane"


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    machine = Box(tmp_path, monkeypatch)
    yield machine
    try:
        cli.main(["stop", "--json"])
    except SystemExit:
        pass
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and any(_answers(p) for p in machine.ports.values()):
        time.sleep(0.1)


# --- the declaration file -------------------------------------------------------------------------


def test_a_valid_file_lists_every_model(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", extra="    note: sensitive data stays here\n"), box.entry("beta"))
    code, out = box.run(capsys, "status")
    assert code == 0 and out["ok"] is True
    assert [m["name"] for m in out["models"]] == ["alpha", "beta"]
    assert out["models"][0]["note"] == "sensitive data stays here"
    assert [m["responding"] for m in out["models"]] == [False, False]


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("models: [", "not valid YAML"),
        ("models: {}\n", "list"),
        ("models:\n  - name: a\n    start: run-it --now\n    health: http://127.0.0.1:1/x\n    opencode_model: l/a\n", "start"),
        ("models:\n  - name: a\n    start: [x]\n    health: http://example.com/v1/models\n    opencode_model: l/a\n", "local"),
        ("models:\n  - name: a\n    start: [x]\n    health: http://127.0.0.1:1/x\n", "opencode_model"),
        ("models:\n  - name: a\n    start: [x]\n    stop: halt\n    health: http://127.0.0.1:1/x\n    opencode_model: l/a\n", "stop"),
        ("models:\n  - name: a\n    start: [x]\n    health: http://127.0.0.1:1/x\n    opencode_model: l/a\n"
         "  - name: a\n    start: [x]\n    health: http://127.0.0.1:2/x\n    opencode_model: l/b\n", "twice"),
    ],
)
def test_a_broken_file_is_refused_with_a_clear_json_error(box: Box, capsys, text: str, needle: str) -> None:
    box.file.write_text(text, encoding="utf-8")
    for verb in (["status"], ["use", "a"], ["stop"]):
        code, out = box.run(capsys, *verb)
        assert code == 2
        assert out["ok"] is False and out["error"] == "invalid_config"
        assert needle in out["message"]


def test_a_missing_file_says_where_it_should_be(box: Box, capsys) -> None:
    code, out = box.run(capsys, "status")
    assert code == 2 and out["error"] == "no_models_file"
    assert str(box.file) in out["message"]


def test_an_unknown_model_is_named(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    code, out = box.run(capsys, "use", "gamma")
    assert code == 2 and out["error"] == "unknown_model" and "alpha" in out["message"]


# --- use ------------------------------------------------------------------------------------------


def test_use_starts_the_model_and_marks_it_in_use(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    code, out = box.run(capsys, "use", "alpha")
    assert code == 0 and out["ok"] is True and out["action"] == "started"
    assert out["model"] == "alpha" and out["opencode_model"] == "local/alpha"
    assert _answers(box.ports["alpha"]) and not _answers(box.ports["beta"])
    until = datetime.fromisoformat(out["until"])
    assert timedelta(minutes=14) < until - datetime.now(timezone.utc) <= timedelta(minutes=15)


def test_use_of_the_same_model_renews_without_restarting(box: Box, capsys, monkeypatch) -> None:
    box.declare(box.entry("alpha"))
    _, first = box.run(capsys, "use", "alpha", "--minutes", "5")
    pid = json.loads((box.state_dir() / "models" / "started.json").read_text(encoding="utf-8"))["alpha"]["pid"]
    code, second = box.run(capsys, "use", "alpha", "--minutes", "30")
    assert code == 0 and second["action"] == "renewed"
    assert datetime.fromisoformat(second["until"]) > datetime.fromisoformat(first["until"]) + timedelta(minutes=20)
    assert json.loads((box.state_dir() / "models" / "started.json").read_text(encoding="utf-8"))["alpha"]["pid"] == pid


def test_use_of_another_model_is_refused_while_the_first_is_busy(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    _, first = box.run(capsys, "use", "alpha")
    code, out = box.run(capsys, "use", "beta")
    assert code == 3 and out["ok"] is False and out["error"] == "busy"
    assert "in use by alpha until" in out["message"]
    assert _answers(box.ports["alpha"]) and not _answers(box.ports["beta"])


def test_force_takes_the_machine_from_the_busy_model(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    box.run(capsys, "use", "alpha")
    code, out = box.run(capsys, "use", "beta", "--force")
    assert code == 0 and out["action"] == "started" and out["stopped"] == ["alpha"]
    assert _answers(box.ports["beta"]) and not _answers(box.ports["alpha"])


def test_another_model_is_accepted_after_the_use_expires(box: Box, capsys, monkeypatch) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    box.run(capsys, "use", "alpha", "--minutes", "5")
    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    monkeypatch.setattr(slot_state, "now", lambda: later)
    code, out = box.run(capsys, "use", "beta")
    assert code == 0 and out["stopped"] == ["alpha"]
    assert _answers(box.ports["beta"]) and not _answers(box.ports["alpha"])


def test_a_model_that_dies_does_not_keep_the_machine(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    box.run(capsys, "use", "alpha")
    urllib.request.urlopen(f"http://127.0.0.1:{box.ports['alpha']}/quit", timeout=5).read()
    deadline = time.monotonic() + 5
    while _answers(box.ports["alpha"]) and time.monotonic() < deadline:
        time.sleep(0.1)
    code, out = box.run(capsys, "use", "beta")
    assert code == 0 and out["ok"] is True


def test_a_model_that_crashes_is_cleaned_up_and_explained(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", script="crash.py"))
    code, out = box.run(capsys, "use", "alpha")
    assert code == 1 and out["error"] == "start_failed"
    assert "exited with code 3" in out["message"]
    assert any("boom: out of memory" in line for line in out["log_tail"])
    assert any("last words" in line for line in out["log_tail"])
    assert not (box.state_dir() / "models" / "usage.json").exists()
    _, status = box.run(capsys, "status")
    assert status["in_use"] is None


def test_a_model_that_never_answers_is_stopped_and_explained(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", script="hang.py", extra="    start_timeout_seconds: 1\n"))
    code, out = box.run(capsys, "use", "alpha")
    assert code == 1 and out["error"] == "start_failed" and "did not answer" in out["message"]
    pid = out["pid"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and model_slot.pid_alive(pid):
        time.sleep(0.1)
    assert not model_slot.pid_alive(pid)


def test_a_missing_start_program_is_explained(box: Box, capsys) -> None:
    box.declare(
        "  - name: alpha\n    start: [no-such-program-anywhere]\n"
        f"    health: http://127.0.0.1:{box.ports['alpha']}/v1/models\n    opencode_model: l/a\n"
    )
    code, out = box.run(capsys, "use", "alpha")
    assert code == 1 and out["error"] == "start_failed" and "no-such-program-anywhere" in out["message"]


def test_two_uses_launched_together_leave_one_winner(box: Box) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    env = dict(os.environ, PYTHONPATH=str(SCRIPTS_DIR), NEXGEN_LANG="en")
    procs = [
        subprocess.Popen(
            [sys.executable, "-m", "nexgen_local", "use", name, "--json"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        for name in ("alpha", "beta")
    ]
    results = [(p.wait(timeout=60), p.stdout.read()) for p in procs]
    codes = sorted(code for code, _ in results)
    assert codes[0] == 0 and codes[1] != 0, results
    for _, out in results:
        json.loads(out)
    assert sum(_answers(p) for p in box.ports.values()) == 1


# --- stop and status ------------------------------------------------------------------------------


def test_stop_stops_the_model_and_frees_the_use(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    box.run(capsys, "use", "alpha")
    code, out = box.run(capsys, "stop")
    assert code == 0 and out["stopped"] == ["alpha"]
    deadline = time.monotonic() + 5
    while _answers(box.ports["alpha"]) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _answers(box.ports["alpha"])
    code, _ = box.run(capsys, "use", "beta")
    assert code == 0


def test_stop_without_a_stop_command_ends_the_process_it_started(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    box.run(capsys, "use", "alpha")
    pid = json.loads((box.state_dir() / "models" / "started.json").read_text(encoding="utf-8"))["alpha"]["pid"]
    code, out = box.run(capsys, "stop")
    assert code == 0 and out["stopped"] == ["alpha"]
    assert not _answers(box.ports["alpha"])
    deadline = time.monotonic() + 5
    while model_slot.pid_alive(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not model_slot.pid_alive(pid)


def test_stop_refuses_a_model_it_has_no_way_to_stop(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    proc = subprocess.Popen([sys.executable, str(box.tmp / "fake.py"), str(box.ports["alpha"])])
    try:
        deadline = time.monotonic() + 10
        while not _answers(box.ports["alpha"]) and time.monotonic() < deadline:
            time.sleep(0.1)
        code, out = box.run(capsys, "stop")
        assert code == 1 and out["error"] == "stop_failed" and "alpha" in out["message"]
        assert _answers(box.ports["alpha"])
    finally:
        proc.kill()
        proc.wait()


def test_status_reports_two_models_answering_together_as_a_problem(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    procs = [subprocess.Popen([sys.executable, str(box.tmp / "fake.py"), str(p)]) for p in box.ports.values()]
    try:
        deadline = time.monotonic() + 10
        while not all(_answers(p) for p in box.ports.values()) and time.monotonic() < deadline:
            time.sleep(0.1)
        code, out = box.run(capsys, "status")
        assert code == 0
        assert out["problems"] and "alpha" in out["problems"][0] and "beta" in out["problems"][0]
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()


def _start_by_hand(box: Box, *names: str) -> list:
    """Start the fake models the way a person would: not through `nexgen local use`."""
    procs = [subprocess.Popen([sys.executable, str(box.tmp / "fake.py"), str(box.ports[n])]) for n in names]
    deadline = time.monotonic() + 10
    while not all(_answers(box.ports[n]) for n in names) and time.monotonic() < deadline:
        time.sleep(0.1)
    return procs


def test_status_names_a_model_started_by_hand_outside_the_lock_with_the_remedy(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    procs = _start_by_hand(box, "alpha")
    try:
        code, out = box.run(capsys, "status")
        assert code == 0
        assert out["safe"] is False
        assert out["outside_the_lock"] == ["alpha"] and out["running_together"] == []
        assert "outside the lock" in out["problems"][0] and "nexgen local use" in out["problems"][0]
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()


def test_status_flags_both_fields_when_two_models_answer_and_none_is_held(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    procs = _start_by_hand(box, "alpha", "beta")
    try:
        _, out = box.run(capsys, "status")
        assert out["safe"] is False
        assert out["running_together"] == ["alpha", "beta"] and out["outside_the_lock"] == ["alpha", "beta"]
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()


def test_status_is_safe_when_nothing_answers_or_the_only_answering_model_is_held(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    _, idle = box.run(capsys, "status")
    assert idle["safe"] is True and idle["outside_the_lock"] == [] and idle["problems"] == []
    box.run(capsys, "use", "alpha")
    _, held = box.run(capsys, "status")
    assert held["safe"] is True and held["running_together"] == [] and held["outside_the_lock"] == []


def test_status_text_prints_the_problem_and_its_remedy(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    procs = _start_by_hand(box, "alpha")
    try:
        capsys.readouterr()
        assert cli.main(["status"]) == 0
        assert "nexgen local use" in capsys.readouterr().out
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()


def test_status_shows_who_is_in_use_until_when(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    _, used = box.run(capsys, "use", "alpha")
    _, out = box.run(capsys, "status")
    assert out["in_use"] == {"model": "alpha", "until": used["until"]}
    assert out["models"][0]["responding"] is True and out["models"][0]["in_use"] is True


def test_status_never_writes(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    before = sorted(p.relative_to(box.tmp).as_posix() for p in box.tmp.rglob("*"))
    box.run(capsys, "status")
    assert sorted(p.relative_to(box.tmp).as_posix() for p in box.tmp.rglob("*")) == before
    box.run(capsys, "use", "alpha")
    snapshot = {p: p.read_bytes() for p in box.state_dir().rglob("*") if p.is_file() and p.suffix == ".json"}
    box.run(capsys, "status")
    assert snapshot == {p: p.read_bytes() for p in box.state_dir().rglob("*") if p.is_file() and p.suffix == ".json"}


class _NoStdin:
    def read(self, *a):
        raise AssertionError("the command read stdin")

    readline = readlines = __next__ = read


def test_no_command_reads_stdin(box: Box, capsys, monkeypatch) -> None:
    box.declare(box.entry("alpha"))
    monkeypatch.setattr(sys, "stdin", _NoStdin())
    for verb in (["status"], ["use", "alpha"], ["use", "alpha"], ["stop"]):
        code, _ = box.run(capsys, *verb)
        assert code == 0


def test_the_text_output_is_plain_without_json(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    capsys.readouterr()
    assert cli.main(["use", "alpha"]) == 0
    assert "alpha" in capsys.readouterr().out
    assert cli.main(["status"]) == 0
    assert "alpha" in capsys.readouterr().out


# --- --dry-run: say what would happen, start and stop nothing --------------------------------------


def test_use_dry_run_says_what_it_would_do_and_starts_nothing(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    code, out = box.run(capsys, "use", "alpha", "--dry-run")
    assert code == 0 and out["dry_run"] is True and out["action"] == "would-start"
    assert out["model"] == "alpha" and out["would_stop"] == []
    assert not _answers(box.ports["alpha"]) and not box.state_dir().exists()


def test_use_dry_run_names_the_busy_model_like_the_real_command(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    box.run(capsys, "use", "alpha")
    code, out = box.run(capsys, "use", "beta", "--dry-run")
    assert code == 3 and out["error"] == "busy" and out["holder"] == "alpha"
    code, out = box.run(capsys, "use", "beta", "--dry-run", "--force")
    assert code == 0 and out["would_stop"] == ["alpha"]
    assert _answers(box.ports["alpha"]) and not _answers(box.ports["beta"])


def test_stop_dry_run_lists_what_answers_and_stops_nothing(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", stop=True), box.entry("beta"))
    box.run(capsys, "use", "alpha")
    code, out = box.run(capsys, "stop", "--dry-run")
    assert code == 0 and out["dry_run"] is True and out["would_stop"] == ["alpha"] and out["stopped"] == []
    assert _answers(box.ports["alpha"])

