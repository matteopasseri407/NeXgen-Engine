"""The gate refuses a new launch that leaves the child without a console: on Windows it puts windows on screen."""
from __future__ import annotations

import pytest

from nexgen_core.discipline import cli

NODE = "spawn(node, [script], { stdio: 'ignore', windowsHide: true, detached: %s });\n"
FLAG = "DETACHED_" "PROCESS"  # in two pieces: the suite's own window guard reads this file as text
PYTHON = f"import subprocess\nsubprocess.Popen(argv, creationflags=subprocess.{FLAG})\n"


def _gate(repo, capsys, name: str, text: str, before: str | None = None) -> tuple[int, str]:
    if before is not None:
        repo.write(name, before)
        repo.commit("before")
    base = repo.git("rev-parse", "HEAD")
    repo.write(name, text)
    repo.commit("change")
    code = cli.main(["check", "--base", base])
    return code, capsys.readouterr().out


@pytest.mark.parametrize("name, text", [
    ("web/start.ts", NODE % "true"),
    ("hook.mjs", "const options = {\n  detached: true,\n};\n"),
    ("tests/start.test.ts", NODE % "true"),  # a test filled a screen: tests are judged too
    ("tool.py", PYTHON),
    ("tool2.py", f"from subprocess import {FLAG}, Popen\nflags = {FLAG}\nPopen(argv, creationflags=flags)\n"),
])
def test_a_new_consoleless_launch_is_refused(repo, capsys, name, text):
    code, out = _gate(repo, capsys, name, text)
    assert code == 1
    assert name in out and "no console" in out


@pytest.mark.parametrize("name, text", [
    ("a.ts", NODE % "process.platform !== 'win32'"),
    ("b.ts", NODE % "false"),
    ("c.ts", "// detached: true would open a window here\nspawn(node, [], { windowsHide: true });\n"),
    ("d.mjs", '// nexgen: allow reason="the program is pythonw, which never gets a console"\n' + NODE % "true"),
    ("e.py", '"""Never DETACHED_PROCESS."""\nimport subprocess\nsubprocess.run(argv)\n'),
    ("f.py", "FLAGS = DETACHED_PROCESS  # nexgen: allow reason=\"a mask that removes the flag\"\n"),
])
def test_a_launch_with_a_console_or_a_reason_passes(repo, capsys, name, text):
    code, out = _gate(repo, capsys, name, text)
    assert code == 0, out


def test_a_launch_that_was_already_there_is_not_counted_again(repo, capsys):
    code, out = _gate(repo, capsys, "old.ts", NODE % "true" + "const x = 1;\n", before=NODE % "true")
    assert code == 0, out
