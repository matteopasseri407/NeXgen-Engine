"""`nexgen local gate status` with the gate down and its model up: it says nobody will stop it, and what to run.

The gate stops only the models it started itself, so the command depends on who started this one. No model and no
gate are started: what answers is replaced.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_local import cli, gate, model_slot  # noqa: E402
from nexgen_local.cmds import gate as gate_cmds  # noqa: E402
from nexgen_local.models_config import GateSpec, ModelSpec  # noqa: E402

SPEC = ModelSpec("quiet", ("llama-server",), None, "http://127.0.0.1:1/health", "local/quiet", "", 5,
                 gate=GateSpec(port=8090, idle_minutes=7))


@pytest.fixture
def status(tmp_path, monkeypatch, capsys):
    """What `local gate status` prints, for a gate and a model in the given states."""
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(gate_cmds, "load_models", lambda: [SPEC])
    monkeypatch.setattr(gate, "answers", lambda port, name: False)

    def said(*, running: bool, up: bool, by_gate: bool = False, language: str = "en") -> str:
        monkeypatch.setattr(gate.model_process, "is_ours", lambda record: running)
        monkeypatch.setattr(model_slot, "probe", lambda spec: up)
        if by_gate:
            gate.mark_started("quiet")
        i18n.set_language(language)
        try:
            assert cli.main(["gate", "status"]) == 0
        finally:
            i18n.set_language(None)
        return capsys.readouterr().out

    return said


def test_a_model_left_on_by_someone_else_is_to_be_stopped_by_hand(status):
    out = status(running=False, up=True)
    assert "nothing will stop quiet" in out and "nexgen local stop" in out and "gate start" not in out


def test_a_model_the_gate_started_is_stopped_once_the_gate_runs_again(status):
    out = status(running=False, up=True, by_gate=True)
    assert "nothing will stop quiet" in out and "nexgen local gate start" in out and "7" in out


def test_the_warning_is_italian_too(status):
    assert "nessuno spegnerà quiet" in status(running=False, up=True, language="it")


@pytest.mark.parametrize("running, up", [(True, True), (False, False)])
def test_nothing_to_warn_about(status, running, up):
    assert "nothing will stop" not in status(running=running, up=up)
