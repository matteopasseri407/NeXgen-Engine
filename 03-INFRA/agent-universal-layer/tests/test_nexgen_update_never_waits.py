"""An update never waits for a person who is not there.

A bot runs `nexgen update` in a terminal that has no keyboard: stdin is open but nobody writes to it. Every
question, in the updater or in a program it starts (git for a password, gpg or ssh for a passphrase, pip), then
waits forever. Measured on a throwaway clone of the engine, with the real command line.
"""
from __future__ import annotations

import importlib.util
import io
import os
import subprocess
import sys

from conftest import REAL_VAULT
from test_nexgen_update_command import _env, _git, _upgrade_fixture

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"
#: Long enough for a loaded machine to start an interpreter, short enough to fail a command that waits.
START_SECONDS = 20.0


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_never_waits", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _NoKeyboard:
    def isatty(self) -> bool:
        return False


def test_without_a_keyboard_and_without_yes_the_update_stops_at_once_and_says_what_to_type(tmp_path, monkeypatch, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    monkeypatch.setattr(sys, "stdin", _NoKeyboard())

    result = updater.main(["--allow-unverified"], environ=_env(engine))

    assert result == 2
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    error = capsys.readouterr().err
    assert "nexgen update --yes" in error
    assert "no keyboard" in error


class _ClosedButCalledATerminal(io.StringIO):
    """Windows reports the NUL device as a terminal: the check passes and the read finds the end of the input."""

    def isatty(self) -> bool:
        return True


def test_a_closed_stdin_that_claims_to_be_a_terminal_ends_like_no_keyboard(tmp_path, monkeypatch, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    monkeypatch.setattr(sys, "stdin", _ClosedButCalledATerminal(""))

    result = updater.main(["--allow-unverified"], environ=_env(engine))

    assert result == 2
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "nexgen update --yes" in capsys.readouterr().err


def test_a_command_the_updater_starts_never_inherits_the_keyboard(tmp_path):
    """The child reads stdin. With the terminal's own stdin it would wait forever; with none it sees the end."""
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(SCRIPT.parent.parent)!r})\n"
        "from pathlib import Path\n"
        "from nexgen_core import updater\n"
        "done = updater._run([sys.executable, '-c', 'import sys; print(repr(sys.stdin.read()))'],"
        " cwd=Path('.'), check=False, capture=False)\n"
        "sys.exit(done.returncode)\n",
        encoding="utf-8",
    )
    # An open pipe nobody writes to: what a terminal without a keyboard looks like to a child.
    proc = subprocess.Popen([sys.executable, str(probe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        proc.wait(timeout=START_SECONDS)
        out = proc.stdout.read()
    except subprocess.TimeoutExpired:
        proc.kill()
        raise AssertionError("a command started by the updater waited for the keyboard")
    finally:
        proc.stdin.close()
    assert out.strip() == "''"


def test_a_command_the_updater_starts_never_prompts_even_when_the_environment_allows_it(tmp_path, monkeypatch):
    updater = _load_updater()
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "1")
    done = updater._run(
        [sys.executable, "-c", "import os; print(os.environ['GIT_TERMINAL_PROMPT'], os.environ['SSH_ASKPASS_REQUIRE'])"],
        cwd=tmp_path,
    )
    assert done.stdout.split() == ["0", "never"]


def test_the_release_lookup_never_asks_either(tmp_path, monkeypatch):
    from nexgen_core import update_channel

    seen: dict = {}

    def fake_run(argv, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(update_channel.subprocess, "run", fake_run)
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "1")
    update_channel._git(tmp_path, "status")
    assert seen["stdin"] is subprocess.DEVNULL
    assert seen["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert os.environ["GIT_TERMINAL_PROMPT"] == "1", "the caller's own environment is left alone"
