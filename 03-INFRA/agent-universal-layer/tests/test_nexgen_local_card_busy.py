"""The card guard: free video memory and running games, read without launching anything real.

`nvidia-smi` and the system's process table are replaced here, so a machine with a card, without
one, or with a game running all behave the same; the gate's own refusal is in
`test_nexgen_local_gate.py`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_local import models_config, video_memory  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _smi(monkeypatch, output, *, found: str | None = "nvidia-smi"):
    """`nvidia-smi` answering `output`, or raising when it is an exception; returns the commands asked."""
    asked: list[list[str]] = []
    monkeypatch.setattr(video_memory.shutil, "which", lambda name: found)

    def run(argv, **kwargs):
        asked.append(argv)
        if isinstance(output, Exception):
            raise output
        return SimpleNamespace(stdout=output)

    monkeypatch.setattr(video_memory.subprocess, "run", run)
    return asked


# --- free video memory --------------------------------------------------------------------------------


def test_free_video_memory_is_what_nvidia_smi_says_is_unused(monkeypatch) -> None:
    asked = _smi(monkeypatch, "2048, 12288\n")
    assert video_memory.free_gb() == 10.0
    assert any("--query-gpu=memory.used,memory.total" in argv for argv in asked)


def test_two_cards_are_added_together(monkeypatch) -> None:
    _smi(monkeypatch, "1024, 8192\n2048, 12288\n")
    assert video_memory.free_gb() == 17.0


def test_no_nvidia_smi_means_no_block(monkeypatch) -> None:
    _smi(monkeypatch, "", found=None)
    assert video_memory.free_gb() is None
    assert video_memory.wait_for_memory(10, seconds=0) is None


def test_a_failing_nvidia_smi_means_no_block(monkeypatch) -> None:
    _smi(monkeypatch, OSError("no driver"))
    assert video_memory.free_gb() is None
    assert video_memory.wait_for_memory(10, seconds=0) is None


def test_little_free_memory_is_a_reason_not_to_start(monkeypatch) -> None:
    _smi(monkeypatch, "9000, 12288\n")  # 3.2 GB free
    assert video_memory.wait_for_memory(8, seconds=0) == "3.21 GB free, 8 GB needed"
    assert video_memory.wait_for_memory(2, seconds=0) is None


def test_a_need_larger_than_the_whole_card_does_not_block(monkeypatch) -> None:
    """The 8 GB default must not refuse every start on a 6 GB card: the declaration is what checks the fit."""
    _smi(monkeypatch, "1024, 6144\n")
    assert video_memory.wait_for_memory(8, seconds=0) is None


def test_the_wait_gives_a_stopped_sibling_time_to_free_its_memory(monkeypatch) -> None:
    answers = iter([(2.0, 12.0), (4.0, 12.0), (9.0, 12.0)])
    monkeypatch.setattr(video_memory, "memory_gb", lambda: next(answers, (9.0, 12.0)))
    assert video_memory.wait_for_memory(8, seconds=5) is None


def test_the_wait_still_refuses_when_the_memory_never_frees(monkeypatch) -> None:
    monkeypatch.setattr(video_memory, "memory_gb", lambda: (2.0, 12.0))
    assert video_memory.wait_for_memory(8, seconds=0.2) == "2.0 GB free, 8 GB needed"


# --- the games the person named ------------------------------------------------------------------------


def test_a_named_game_running_is_a_reason_not_to_start(monkeypatch) -> None:
    monkeypatch.setattr(video_memory, "memory_gb", lambda: None)
    monkeypatch.setattr(video_memory, "_running_images", lambda: {"forzahorizon6", "explorer"})
    assert video_memory.game_running(("ForzaHorizon6.exe",)) == "ForzaHorizon6.exe"
    assert video_memory.game_running(("another-game",)) is None


def test_an_unreadable_process_list_blocks_nothing(monkeypatch) -> None:
    monkeypatch.setattr(video_memory, "memory_gb", lambda: None)
    monkeypatch.setattr(video_memory, "_running_images", lambda: None)
    assert video_memory.game_running(("forzahorizon6",)) is None


def test_the_running_programs_are_read_from_the_system_table(monkeypatch) -> None:
    monkeypatch.setattr(video_memory, "_on_windows", lambda: True)
    monkeypatch.setattr(
        video_memory.subprocess, "run",
        lambda argv, **kwargs: SimpleNamespace(stdout='"ForzaHorizon6.exe","1234","Console","1","1,000 K"\n'))
    assert video_memory._running_images() == {"forzahorizon6"}


def test_the_programs_are_read_from_ps_elsewhere(monkeypatch) -> None:
    monkeypatch.setattr(video_memory, "_on_windows", lambda: False)
    monkeypatch.setattr(
        video_memory.subprocess, "run", lambda argv, **kwargs: SimpleNamespace(stdout="python\nForzaHorizon6\n"))
    assert video_memory._running_images() == {"python", "forzahorizon6"}


# --- the declaration -----------------------------------------------------------------------------------


def _row() -> dict:
    return {"name": "own", "start": ["true"], "health": "http://127.0.0.1:1/health",
            "opencode_model": "local/own"}


def _declare(tmp_path: Path, monkeypatch, document: dict) -> None:
    path = tmp_path / "local-models.yaml"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(path))


def test_the_game_list_defaults_to_forza_horizon_six(tmp_path: Path, monkeypatch) -> None:
    _declare(tmp_path, monkeypatch, {"models": [_row()]})
    assert models_config.load_models()[0].game_processes == ("forzahorizon6",)


def test_the_game_list_is_configurable(tmp_path: Path, monkeypatch) -> None:
    _declare(tmp_path, monkeypatch, {"game_processes": ["game.exe", "another"], "models": [_row()]})
    assert models_config.load_models()[0].game_processes == ("game.exe", "another")


def test_an_empty_game_list_turns_the_game_check_off(tmp_path: Path, monkeypatch) -> None:
    _declare(tmp_path, monkeypatch, {"game_processes": [], "models": [_row()]})
    assert models_config.load_models()[0].game_processes == ()


def test_a_broken_game_list_is_refused(tmp_path: Path, monkeypatch) -> None:
    _declare(tmp_path, monkeypatch, {"game_processes": "forzahorizon6", "models": [_row()]})
    with pytest.raises(models_config.ModelsConfigError) as caught:
        models_config.load_models()
    assert caught.value.code == "invalid_config" and "game_processes" in caught.value.message
