"""`nexgen local add|remove|list`: they edit the person's declaration and nothing else."""
# ruff: noqa: F811
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_engines_box import Box, free_port  # noqa: E402

from nexgen_core import i18n  # noqa: E402
from nexgen_local.models_config import load_models  # noqa: E402


@pytest.fixture
def box(tmp_path, monkeypatch):
    i18n.set_language("en")
    machine = Box(tmp_path, monkeypatch)
    yield machine
    machine.close()
    i18n.set_language(None)


def test_add_list_and_remove_edit_the_file_and_keep_the_persons_lines(box: Box, capsys):
    box.file.write_text("# my card\ngpu_vram_gb: 12\nmodels:\n  - name: own   # my launcher\n    start: [x]\n"
                        "    health: http://127.0.0.1:8099/h\n    opencode_model: local/own\n", encoding="utf-8")
    before = box.file.read_text(encoding="utf-8")
    argv = ("add", "tiny", "--model", str(box.gguf), "--ctx", "8192", "--vram-gb", "3", "--preset", "qwen4")
    code, out = box.run(capsys, *argv, "--dry-run")
    assert code == 0 and out["changed"] is False and box.file.read_text(encoding="utf-8") == before
    code, out = box.run(capsys, *argv)
    assert code == 0 and out["preset_source"] == "https://unsloth.ai/docs/models/qwen4"
    assert out["model"]["sampling"]["top_k"] == 20 and out["model"]["port"] >= 8080
    assert box.file.read_text(encoding="utf-8").startswith(before)
    _, listed = box.run(capsys, "list")
    assert [(m["name"], m["engine"]) for m in listed["models"]] == [("own", "own commands"), ("tiny", "llama.cpp")]
    assert box.run(capsys, "remove", "tiny", "--dry-run")[1]["changed"] is False
    assert box.run(capsys, "remove", "tiny")[0] == 0
    assert box.file.read_text(encoding="utf-8") == before


def test_add_creates_the_file_and_removing_the_last_model_leaves_it_valid(box: Box, capsys):
    port = free_port()
    code, _ = box.run(capsys, "add", "tiny", "--model", str(box.gguf), "--port", str(port))
    assert code == 0 and [s.port for s in load_models()] == [port]
    assert box.run(capsys, "remove", "tiny")[0] == 0
    assert load_models() == []
    assert box.run(capsys, "status")[1]["models"] == []
    assert box.run(capsys, "add", "again", "--model", str(box.gguf), "--port", str(port))[0] == 0
    assert [s.name for s in load_models()] == ["again"]


def test_add_declares_a_strata_profile_by_the_name_of_its_key_variable(box: Box, capsys):
    code, out = box.run(capsys, "add", "big", "--engine", "strata", "--profile", "app-1", "--api-key-env", "STRATA_KEY")
    assert code == 0 and out["model"] == {
        "name": "big", "engine": "strata", "port": 8080, "profile": "app-1", "api_key_env": "STRATA_KEY"}


@pytest.mark.parametrize(("argv", "error"), [
    (("add", "x", "--model", "/nowhere.gguf"), "model_file_missing"),
    (("add", "x", "--engine", "strata"), "invalid_value"),
    (("add", "bad name", "--model", "/nowhere.gguf"), "invalid_name"),
    (("remove", "ghost"), "unknown_model"),
])
def test_a_wrong_declaration_command_writes_nothing(box: Box, capsys, argv, error):
    box.declare(box.llama_row("tiny"))
    before = box.file.read_bytes()
    code, out = box.run(capsys, *argv)
    assert (code, out["ok"], out["error"]) == (2, False, error) and out["remedy"]
    assert box.file.read_bytes() == before


def test_a_running_model_is_not_taken_out(box: Box, capsys):
    box.declare(box.llama_row("tiny"))
    assert box.run(capsys, "use", "tiny")[0] == 0
    code, out = box.run(capsys, "remove", "tiny")
    assert (code, out["error"]) == (2, "model_running")
