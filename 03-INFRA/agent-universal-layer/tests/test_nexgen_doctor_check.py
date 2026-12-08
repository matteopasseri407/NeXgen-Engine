"""`nexgen doctor --check`: the precheck of the weekly health round."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import doctor, i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import CheckOutcome, Report, Severity  # noqa: E402


def _report(monkeypatch, *severities):
    report = Report()
    for number, severity in enumerate(severities):
        report.add(CheckOutcome(id=f"x.{number}", severity=severity, message="m"))
    monkeypatch.setattr(doctor, "diagnose", lambda **_kwargs: report)
    i18n.set_language("en")


@pytest.mark.parametrize("severities, code", [
    ((), 1), ((Severity.OK, Severity.SKIPPED), 1), ((Severity.OK, Severity.WARN), 0), ((Severity.BROKEN,), 0),
])
def test_it_exits_zero_only_when_something_needs_attention(monkeypatch, capsys, severities, code):
    _report(monkeypatch, *severities)

    assert main(["doctor", "--check"]) == code
    assert capsys.readouterr().out.count("\n") == 1


def test_json_says_the_same(monkeypatch, capsys):
    _report(monkeypatch, Severity.BROKEN, Severity.WARN)

    assert main(["doctor", "--check", "--json"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert (answer["dirty"], answer["fail"], answer["warn"]) == (True, 1, 1)


def test_it_refuses_to_repair(monkeypatch, capsys):
    _report(monkeypatch)

    assert main(["doctor", "--check", "--fix"]) == 2
    assert "only reads" in capsys.readouterr().err
