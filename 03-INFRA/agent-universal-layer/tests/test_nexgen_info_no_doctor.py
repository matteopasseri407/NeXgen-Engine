"""`nexgen info --json --no-doctor`: the quick read a panel can ask for on opening.

`info` ran the whole machine check to fill one line, so every reader paid for a
doctor it had not asked for. With the flag the check does not run and `doctor`
is null; everything else is the same object.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import engine as engine_cli  # noqa: E402
from nexgen_core.tools import info as info_tool  # noqa: E402


def _args(*words: str):
    import argparse

    parser = argparse.ArgumentParser()
    engine_cli._register_info(parser.add_subparsers())
    return parser.parse_args(["info", *words])


def test_no_doctor_never_runs_the_machine_check(sandbox, monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("the machine check ran")

    monkeypatch.setattr(info_tool, "_doctor_summary", forbidden)
    args = _args("--json", "--no-doctor")

    assert args.func(args) == 0

    answer = json.loads(capsys.readouterr().out)
    assert answer["doctor"] is None
    assert "extensions" in answer and "version" in answer


def test_without_the_flag_the_check_is_still_reported(sandbox, monkeypatch, capsys):
    monkeypatch.setattr(info_tool, "_doctor_summary", lambda *_args: "stand-in verdict")
    args = _args("--json")

    assert args.func(args) == 0

    assert json.loads(capsys.readouterr().out)["doctor"] == "stand-in verdict"
