"""An update that is killed in the middle of any step is repaired by the next one.

Closing the terminal or cutting the power can stop the updater anywhere. The machine must then be on the version
it had, or on the new one completely, never between the two, and the next `nexgen update` has to start clean.
Each case below kills the real updater process tree while one step is running (a fixture command entry
writes a marker and sleeps there), looks at what was left, and runs the update again.
"""
from __future__ import annotations

import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import REAL_VAULT
from test_nexgen_update_command import _env, _git, _write_release

pytestmark = pytest.mark.xdist_group("serial")

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"
ENTRY = "03-INFRA/scripts/nexgen_core/cli/__init__.py"
WAIT_SECONDS = 60.0

#: The fixture command entry. `FIXTURE_STALL` names the step that must hang; `apply` records which tree ran it.
STALLING_ENTRY = '''\
import os, sys, time
from pathlib import Path

verbs = sys.argv[1:]
marker = Path(os.environ["FIXTURE_MARKER_DIR"])
stall = os.environ.get("FIXTURE_STALL", "")


def hang(name):
    (marker / name).write_text("here", encoding="utf-8")
    time.sleep(300)


if verbs[:2] == ["doctor", "--summary"]:
    count = marker / "doctors"
    seen = int(count.read_text()) if count.exists() else 0
    count.write_text(str(seen + 1))
    if stall == ("doctor-before", "doctor-after")[min(seen, 1)]:
        hang(stall)
    print("FAIL=0 OK=1 WARN=0 UNDETERMINED=0")
elif verbs[:1] == ["apply"]:
    if stall == "apply":
        hang("apply")
    version = (Path(__file__).resolve().parents[4] / "VERSION").read_text().strip()
    with open(marker / "applied", "a", encoding="utf-8") as done:
        done.write(version + chr(10))
elif verbs[:2] == ["vault", "push"]:
    if stall == "pin":
        hang("pin")
    import subprocess
    subprocess.run(["git", "add", "--", verbs[-1]], check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "pin"], check=True)
else:
    sys.exit(2)
'''
HOOK = '#!/bin/sh\nif [ "$FIXTURE_STALL" = "merge" ]; then echo here > "$FIXTURE_MARKER_DIR/merge"; sleep 300; fi\n'


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_interrupted", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _stalling(repo: Path, version: str) -> None:
    (repo / ENTRY).write_text(STALLING_ENTRY, encoding="utf-8")
    _git(repo, "commit", "-am", f"release v{version} with a command that can hang")
    _git(repo, "tag", "-f", f"v{version}")


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    """The 0.1.0 clone, with 0.2.0 published, both carrying the hanging entry."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-b", "main")
    _write_release(origin, "0.1.0")
    _stalling(origin, "0.1.0")
    engine = tmp_path / "engine"
    _git(tmp_path, "clone", str(origin), str(engine))
    _write_release(origin, "0.2.0", previous="0.1.0")
    _stalling(origin, "0.2.0")
    hook = engine / ".git" / "hooks" / "post-merge"
    hook.write_text(HOOK, encoding="utf-8")
    hook.chmod(0o755)
    return origin, engine


def _kill_tree(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def _split_data(tmp_path: Path, engine: Path) -> Path:
    """A private data clone beside the engine: the machine that publishes the engine pin."""
    data = tmp_path / "data"
    (data / "99-INDEX").mkdir(parents=True)
    _git(data, "init", "-q", "-b", "main")
    (data / "99-INDEX" / "ENGINE-PIN.txt").write_text(_git(engine, "rev-parse", "HEAD").stdout, encoding="utf-8")
    _git(data, "add", "-A")
    _git(data, "commit", "-q", "-m", "seed engine pin")
    return data


def _run_until_it_hangs_at(step: str, engine: Path, marker: Path, data: Path | None) -> None:
    """Starts the real updater, waits until `step` is the one running, and kills the whole tree."""
    env = {**_env(engine, data), "FIXTURE_STALL": step, "FIXTURE_MARKER_DIR": str(marker), "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}
    log = marker.parent / "updater.log"
    proc = subprocess.Popen(
        [sys.executable, str(SCRIPT), "--yes", "--allow-unverified"], env=env, stdin=subprocess.DEVNULL,
        stdout=log.open("w"), stderr=subprocess.STDOUT, start_new_session=os.name == "posix",
    )
    try:
        deadline = time.monotonic() + WAIT_SECONDS
        while not (marker / step).exists():
            assert proc.poll() is None, f"the updater ended before reaching {step}: {log.read_text(errors='replace')[-800:]}"
            assert time.monotonic() < deadline, f"the updater never reached {step}"
            time.sleep(0.2)
    finally:
        _kill_tree(proc)


@pytest.mark.parametrize("step", ["doctor-before", "merge", "pin", "apply", "doctor-after"])
def test_killed_in_the_middle_of_a_step_the_next_update_leaves_the_machine_whole(tmp_path, monkeypatch, capsys, step):
    from nexgen_core import i18n

    i18n.set_language("en")
    updater = _load_updater()
    _origin, engine = _fixture(tmp_path)
    marker = tmp_path / "marker"
    marker.mkdir()
    state = engine.parent / "state"
    data = _split_data(tmp_path, engine) if step == "pin" else None

    _run_until_it_hangs_at(step, engine, marker, data)

    moved = (engine / "VERSION").read_text(encoding="utf-8").strip()
    assert moved == ("0.1.0" if step == "doctor-before" else "0.2.0")
    assert (state / "nexgen-update.journal.json").exists() == (step != "doctor-before"), "the cut was not recorded"

    monkeypatch.setenv("FIXTURE_MARKER_DIR", str(marker))
    monkeypatch.delenv("FIXTURE_STALL", raising=False)
    assert updater.main(["--yes", "--allow-unverified"], environ={**_env(engine, data), "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}) == 0

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (marker / "applied").read_text(encoding="utf-8").split()[-1] == "0.2.0", "the new tree was never applied"
    assert not (state / "nexgen-update.journal.json").exists(), "the machine is whole but the cut is still on record"
    assert _git(engine, "status", "--porcelain").stdout == ""
    if data is not None:
        assert (data / "99-INDEX" / "ENGINE-PIN.txt").read_text(encoding="utf-8").strip() == _git(engine, "rev-parse", "HEAD").stdout.strip()
        assert _git(data, "status", "--porcelain").stdout == ""
    out = capsys.readouterr().out
    i18n.set_language(None)
    assert ("was cut off" in out) == (step != "doctor-before")
