"""`nexgen local` over models the engine serves itself: llama.cpp and Strata, with pretend programs."""
# ruff: noqa: F811
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_engines_box import Box, answers  # noqa: E402

from nexgen_core import i18n  # noqa: E402
from nexgen_local import model_slot, preflight  # noqa: E402
from nexgen_local.models_config import load_models  # noqa: E402


@pytest.fixture
def box(tmp_path, monkeypatch):
    i18n.set_language("en")
    machine = Box(tmp_path, monkeypatch)
    yield machine
    machine.close()
    i18n.set_language(None)


def test_a_llama_cpp_entry_becomes_the_server_command(box: Box):
    box.declare(box.llama_row("tiny", 8099, ctx=4096, gpu_layers=20, sampling={"temperature": 0.6, "min_p": 0.0},
                              args=["--flash-attn", "on"]))
    spec = load_models()[0]
    assert list(spec.start[1:]) == [
        "-m", box.gguf.as_posix(), "--host", "127.0.0.1", "--port", "8099", "--alias", "tiny",
        "-c", "4096", "-ngl", "20", "--temp", "0.6", "--min-p", "0.0", "--flash-attn", "on"]
    assert spec.health == "http://127.0.0.1:8099/health"
    assert spec.opencode_model == "nexgen-local-tiny/tiny"


def test_use_starts_the_server_waits_for_it_and_stop_ends_it(box: Box, capsys):
    row = box.llama_row("tiny")
    box.declare(row)
    code, out = box.run(capsys, "use", "tiny")
    assert (code, out["action"]) == (0, "started") and answers(row["port"])
    _, status = box.run(capsys, "status")
    assert status["safe"] and status["models"][0]["in_use"]
    code, out = box.run(capsys, "stop")
    assert (code, out["stopped"]) == (0, ["tiny"]) and not answers(row["port"])


def test_two_models_on_one_port_take_turns_and_each_is_told_apart(box: Box, capsys):
    first = box.llama_row("alpha")
    box.declare(first, box.llama_row("beta", first["port"]))
    assert box.run(capsys, "use", "alpha")[0] == 0
    _, status = box.run(capsys, "status")
    assert [m["responding"] for m in status["models"]] == [True, False]
    code, out = box.run(capsys, "use", "beta", "--force")
    assert code == 0 and out["stopped"] == ["alpha"]
    _, status = box.run(capsys, "status")
    assert [m["responding"] for m in status["models"]] == [False, True]


def test_two_models_stay_up_together_only_when_their_memory_fits_the_card(box: Box, capsys):
    box.declare(box.llama_row("alpha", vram_gb=5), box.llama_row("beta", vram_gb=6),
                box.llama_row("big", vram_gb=8), gpu_vram_gb=12)
    assert box.run(capsys, "use", "alpha")[0] == 0
    code, out = box.run(capsys, "use", "beta")
    assert code == 0 and out["stopped"] == []
    _, status = box.run(capsys, "status")
    assert status["safe"] and status["running_together"] == []
    assert [m["in_use"] for m in status["models"]] == [True, True, False]
    code, out = box.run(capsys, "use", "big")
    assert (code, out["error"], out["holder"]) == (3, "busy", "alpha")
    code, out = box.run(capsys, "use", "big", "--force")
    assert code == 0 and out["stopped"] == ["alpha", "beta"]


def test_two_that_do_not_fit_are_reported_with_the_memory_they_need(box: Box, capsys):
    rows = [box.llama_row("alpha", vram_gb=8), box.llama_row("beta", vram_gb=8)]
    box.declare(*rows, gpu_vram_gb=12)
    for spec in load_models():
        model_slot.start_model(spec)  # by hand, behind the lock's back
    _, status = box.run(capsys, "status")
    assert not status["safe"] and status["running_together"] == ["alpha", "beta"]
    assert "16.0 GB" in status["problems"][0]


@pytest.mark.parametrize(("field", "value", "error"), [
    ("program", "no-such-llama-server", "program_missing"),
    ("model", "/nowhere/missing.gguf", "model_file_missing"),
    ("vram_gb", 40, "insufficient_memory"),
])
def test_a_model_that_cannot_start_says_why_and_stops_nothing(box: Box, capsys, field, value, error):
    running = box.llama_row("running")
    box.declare(running, box.llama_row("broken", **{field: value}), gpu_vram_gb=12)
    assert box.run(capsys, "use", "running", "--minutes", "1")[0] == 0
    for argv in (("use", "broken", "--force", "--dry-run"), ("use", "broken", "--force")):
        code, out = box.run(capsys, *argv)
        assert (code, out["ok"], out["error"]) == (1, False, error) and out["remedy"]
    assert answers(running["port"])


def test_a_port_taken_by_another_program_is_named(box: Box, capsys):
    import socket

    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        box.declare(box.llama_row("tiny", other.getsockname()[1]))
        code, out = box.run(capsys, "use", "tiny")
    assert (code, out["error"]) == (1, "port_busy")


def test_a_server_that_runs_out_of_memory_says_so(box: Box, capsys):
    box.declare(box.llama_row("tiny", program=box.program("oom-server", "oom.py")))
    code, out = box.run(capsys, "use", "tiny")
    assert (code, out["error"]) == (1, "insufficient_memory")
    assert "out of memory" in out["log_tail"][0]
    assert preflight.out_of_memory(out["log_tail"])


def test_strata_is_started_and_stopped_by_its_own_runtime_commands_only(box: Box, capsys):
    row = box.strata_row("big", "app-1", "qwen-big")
    box.declare(row)
    code, out = box.run(capsys, "use", "big")
    assert (code, out["action"], out["opencode_model"]) == (0, "started", "nexgen-local-big/qwen-big")
    assert box.run(capsys, "stop")[1]["stopped"] == ["big"] and not answers(row["port"])
    calls = (box.tmp / "strata-calls.txt").read_text().splitlines()
    assert calls == ["runtime start --profile app-1 --wait 30 --json", "runtime stop --profile app-1 --json"]


def test_llama_cpp_and_strata_share_the_one_at_a_time_rule(box: Box, capsys):
    strata = box.strata_row("big", "app-1", "qwen-big")
    llama = box.llama_row("small")
    box.declare(strata, llama)
    assert box.run(capsys, "use", "big")[0] == 0
    code, out = box.run(capsys, "use", "small")
    assert (code, out["error"], out["holder"]) == (3, "busy", "big")
    code, out = box.run(capsys, "use", "small", "--force")
    assert code == 0 and out["stopped"] == ["big"] and not answers(strata["port"])


def test_a_llama_server_on_stratas_port_is_not_mistaken_for_strata(box: Box, capsys):
    llama = box.llama_row("small")
    strata = box.strata_row("big", "app-1", "qwen-big")
    strata["port"] = llama["port"]
    box.declare(llama, strata)
    assert box.run(capsys, "use", "small")[0] == 0
    _, status = box.run(capsys, "status")
    assert [m["responding"] for m in status["models"]] == [True, False]


def test_a_use_recorded_by_the_previous_engine_still_holds_the_machine(box: Box, capsys):
    import json
    from datetime import datetime, timedelta, timezone

    box.declare(box.llama_row("alpha"), box.llama_row("beta"))
    assert box.run(capsys, "use", "alpha")[0] == 0
    until = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(timespec="seconds")
    record = box.home / ".local/state/nexgen/local-lane/models/usage.json"
    record.write_text(json.dumps({"model": "alpha", "until": until}), encoding="utf-8")
    code, out = box.run(capsys, "use", "beta")
    assert (code, out["error"], out["holder"]) == (3, "busy", "alpha")
