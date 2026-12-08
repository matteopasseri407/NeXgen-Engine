"""What a pytest run said about itself, as opposed to the exit code it left.

A process closed from outside exits 1, exactly like failing tests, but it never reaches the line
pytest ends with. So a run counts only when it concluded: that final summary, or pytest's own
refusal to load a conftest (a collection error, which has no summary).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

#: Forced after the project's own options: a doubled `-q` prints no summary, and colour hides it.
PLAIN = ("--verbosity=0", "--color=no")
SUMMARY = re.compile(r"^(?:=+ )?(?P<counts>\d+ \w.*?|no tests ran) in \d+(?:\.\d+)?s\b")
NOT_PASSING = re.compile(r"\b\d+ (?:failed|errors?)\b")
CONFTEST_ERROR = "ImportError while loading conftest"


def is_pytest(argv: list[str]) -> bool:
    return any(Path(word).stem in ("pytest", "py.test") for word in argv)


def _counts(done: subprocess.CompletedProcess) -> str | None:
    """The counts of the final summary, looked for only among the last lines of the output."""
    for line in reversed(done.stdout.strip().splitlines()[-5:]):
        if match := SUMMARY.match(line):
            return match.group("counts")
    return None


def _refused_conftest(done: subprocess.CompletedProcess) -> bool:
    return done.returncode == 4 and CONFTEST_ERROR in done.stdout + done.stderr


def concluded(done: subprocess.CompletedProcess) -> bool:
    return _counts(done) is not None or _refused_conftest(done)


def failed(done: subprocess.CompletedProcess) -> bool:
    """Tests that failed or could not be set up or collected, in pytest's own words."""
    return done.returncode != 0 and (_refused_conftest(done) or bool(NOT_PASSING.search(_counts(done) or "")))
