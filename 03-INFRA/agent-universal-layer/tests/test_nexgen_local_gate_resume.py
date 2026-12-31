"""The gate keeps a Strata model's conversation across an idle stop, and otherwise behaves as before.

The pretend Strata server answers its slot API as `control.json` says (how long the conversation is, how a
save or a restore goes) and writes every call down. One test starts and stops real processes through the
pretend `strata` of `local_engines_box`; in the others the start and the stop are stand-ins, in memory.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from collections import namedtuple
from datetime import timedelta
from pathlib import Path

import pytest
from local_engines_box import Box, answers

from nexgen_core import i18n
from nexgen_local import gate, gate_resume, gate_startup, model_slot, models_config, slot_state, video_memory

SLOT_SERVER = '''
import http.server, json, sys, threading, time
from pathlib import Path
def arg(name, default=""):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
ALIAS, HERE = arg("--alias"), Path(__file__).parent
def control():
    return json.loads((HERE / "control.json").read_text(encoding="utf-8"))
def note(line):
    with (HERE / "calls.txt").open("a", encoding="utf-8") as calls:
        calls.write(line + chr(10))
class H(http.server.BaseHTTPRequestHandler):
    def reply(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if self.path == "/quit":
            self.reply({}); threading.Thread(target=self.server.shutdown).start(); return
        if self.path == "/slots":
            c = control(); note("slots " + str(self.headers.get("Authorization")))
            return self.reply([{"id": 0, "n_prompt_tokens": c["tokens"], "is_processing": c["busy"]}], c["slots"])
        if self.path == "/health":
            return self.reply({"status": "ok", "service": "strata", "model": ALIAS})
        self.reply({"data": [{"id": ALIAS}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.path.startswith("/slots/"):
            note("chat"); return self.reply({"model": ALIAS})
        c, action = control(), self.path.rpartition("=")[2]
        note(action + " " + body["filename"])
        target = Path(c["dir"]) / body["filename"]
        if action == "save" and c["save"] == 200:
            target.write_bytes(b"conversation")
        time.sleep(c[action + "_delay"])
        if action == "restore" and c["restore"] == 200 and not target.is_file():
            return self.reply({"error": {"message": "no saved session"}}, 404)
        if c[action] != 200:
            return self.reply({"error": {"message": "config fingerprint differs"}}, c[action])
        self.reply({"n_saved": c["tokens"], "n_restored": c["tokens"]})
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", int(arg("--port"))), H).serve_forever()
'''

Usage = namedtuple("Usage", "total used free")


class Strata:
    """One or two gated Strata models, their run configs and the pretend server's behaviour."""

    def __init__(self, box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
        self.box = box
        self.patch = monkeypatch
        #: The models that are up, when the start and the stop are stand-ins.
        self.up: set[str] = set()
        self.servers: list[subprocess.Popen] = []
        #: Set by the test that starts real processes, which the box must then stop.
        self.real = False
        (box.tmp / "server.py").write_text(SLOT_SERVER, encoding="utf-8")
        self.how = {"tokens": 30_000, "busy": False, "slots": 200, "save": 200, "restore": 200,
                    "save_delay": 0, "restore_delay": 0, "dir": str(gate_resume.folder())}
        self.set()

    def set(self, **changes) -> None:
        self.how.update(changes)
        (self.box.tmp / "control.json").write_text(json.dumps(self.how), encoding="utf-8")

    def row(self, name: str = "big", *, resume: object = True, saves_to: Path | str | None = None) -> dict:
        row = self.box.strata_row(name, f"profile-{name}", f"qwen-{name}")
        self.run_config(name, gate_resume.folder() if saves_to is None else saves_to)
        block = {"port": self.box.port(), "idle_minutes": 1}
        if resume is not None:
            block["resume_chat"] = resume
        return {**row, "gate": block}

    def run_config(self, name: str, saves_to: Path | str) -> None:
        path = self.box.tmp / f"run-profile-{name}.json"
        run = json.loads(path.read_text(encoding="utf-8"))
        run.pop("slot_save_path", None)
        if str(saves_to):
            run["slot_save_path"] = str(saves_to)
        path.write_text(json.dumps(run), encoding="utf-8")

    def declared(self, *rows: dict) -> list[gate.GateModel]:
        self.box.declare(*rows)
        return gate._models_of(models_config.load_models())

    def models(self, *rows: dict) -> list[gate.GateModel]:
        """The models with their servers already listening: up and down are only what the gate sees."""
        models = self.declared(*rows)
        for model in models:
            self.servers.append(subprocess.Popen([sys.executable, str(self.box.tmp / "server.py"), "--port",
                                                  str(model.spec.port), "--alias", model.spec.served_model]))
        deadline = time.monotonic() + 20
        while not all(answers(model.spec.port) for model in models):
            assert time.monotonic() < deadline, "the pretend servers did not come up"
            time.sleep(0.05)
        self.patch.setattr(model_slot, "probe", lambda spec: spec.name in self.up)
        self.patch.setattr(model_slot, "use", self._use)
        self.patch.setattr(model_slot, "stop_named", self._stop_named)
        return models

    def _use(self, specs, name, *args, **kwargs) -> model_slot.Outcome:
        self.up.add(name)
        return model_slot.Outcome(model_slot.EXIT_OK, {"ok": True})

    def _stop_named(self, specs, name) -> model_slot.Outcome:
        self.up.discard(name)
        return model_slot.Outcome(model_slot.EXIT_OK, {"ok": True, "stopped": [name]})

    def close(self) -> None:
        for server in self.servers:
            server.kill()
            server.wait()
        self.patch.undo()
        if self.real:
            self.box.close()

    def calls(self) -> list[str]:
        path = self.box.tmp / "calls.txt"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def slot_calls(self) -> list[str]:
        return [line.split()[0] for line in self.calls() if line != "chat"]


@pytest.fixture
def strata(tmp_path, monkeypatch):
    i18n.set_language("en")
    box = Box(tmp_path, monkeypatch)
    monkeypatch.setattr(video_memory, "_running_images", lambda: set())
    monkeypatch.setattr(video_memory, "memory_gb", lambda: None)
    monkeypatch.setattr(gate_resume.shutil, "disk_usage", lambda path: Usage(0, 0, 500 * 1024**3))
    made = Strata(box, monkeypatch)
    yield made
    made.close()
    i18n.set_language(None)


def _idle_stop(model: gate.GateModel) -> bool:
    model.last_seen = time.monotonic() - 61
    return model.stop_if_idle()


def _file() -> Path:
    return gate_resume.folder() / gate_resume.FILE_NAME


def test_the_switch_is_off_by_default_and_nothing_is_asked_of_strata(strata):
    model, = strata.models(strata.row(resume=None))
    assert model.spec.gate.resume_chat is False
    model.ensure_up()

    assert _idle_stop(model) is True

    assert strata.calls() == [] and not gate_resume.folder().exists()


def test_an_idle_stop_saves_and_the_next_start_restores_before_the_first_request(strata, capsys):
    strata.real = True
    model, = strata.declared(strata.row())
    server = gate._GateServer(("127.0.0.1", model.spec.gate.port), model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        model.ensure_up()
        assert _idle_stop(model) is True
        assert _file().read_bytes() == b"conversation" and not answers(model.spec.port)

        request = urllib.request.Request(
            f"http://127.0.0.1:{model.spec.gate.port}/v1/chat/completions", data=b"{}",
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=60) as reply:
            assert reply.status == 200
    finally:
        server.shutdown()
        server.server_close()

    assert strata.calls()[-2:] == ["restore chat.session", "chat"]
    assert not _file().exists() and slot_state.read(gate_resume.RECORD) == {}
    log = capsys.readouterr().out
    assert "conversation saved (30000 tokens" in log and "conversation restored" in log
    assert "never-shown" not in log and "slots Bearer never-shown" in strata.calls()


@pytest.mark.parametrize("how", [{"tokens": gate_resume.MIN_TOKENS - 1}, {"busy": True}], ids=["short", "answering"])
def test_a_short_or_busy_conversation_is_not_written(strata, how):
    strata.set(**how)
    model, = strata.models(strata.row())
    model.ensure_up()

    assert _idle_stop(model) is True

    assert strata.slot_calls() == ["slots"] and not _file().exists()


@pytest.mark.parametrize("how", [{"save": 501}, {"save": 507}, {"save": 500}, {"slots": 404}],
                         ids=["does-not-know", "no-room", "failed", "no-slots"])
def test_a_save_that_fails_leaves_the_stop_as_it_was(strata, how, capsys):
    strata.set(**how)
    model, = strata.models(strata.row())
    model.ensure_up()

    assert _idle_stop(model) is True

    assert not strata.up and not _file().exists()
    assert "conversation not saved" in capsys.readouterr().out
    model.ensure_up()
    assert "restore" not in strata.slot_calls()


def test_a_slow_save_is_given_up_at_the_limit(strata, monkeypatch):
    monkeypatch.setattr(gate_resume, "SAVE_SECONDS", 1.0)
    strata.set(save_delay=8)
    model, = strata.models(strata.row())
    model.ensure_up()

    started = time.monotonic()
    assert _idle_stop(model) is True

    assert time.monotonic() - started < 7 and slot_state.read(gate_resume.RECORD) == {}


@pytest.mark.parametrize("status", [400, 404, 500, 501, 503])
def test_a_file_strata_refuses_is_deleted_and_the_model_answers(strata, status, capsys):
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)
    strata.set(restore=status)

    model.ensure_up()

    assert strata.up == {"big"} and not _file().exists()
    assert "conversation not restored" in capsys.readouterr().out


def test_a_slow_restore_holds_the_request_no_longer_than_the_limit(strata, monkeypatch):
    monkeypatch.setattr(gate_resume, "RESTORE_SECONDS", 1.0)
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)
    strata.set(restore_delay=15)

    started = time.monotonic()
    model.ensure_up()

    assert time.monotonic() - started < 6
    assert slot_state.read(gate_resume.RECORD) == {}


def test_a_disk_almost_full_gets_nothing_written(strata, monkeypatch, capsys):
    monkeypatch.setattr(gate_resume.shutil, "disk_usage",
                        lambda path: Usage(0, 0, gate_resume.MIN_FREE_BYTES - 1))
    model, = strata.models(strata.row())
    model.ensure_up()

    assert _idle_stop(model) is True

    assert strata.slot_calls() == ["slots"] and "disk is almost full" in capsys.readouterr().out


@pytest.mark.parametrize("saves_to", ["", "elsewhere"])
def test_a_run_config_that_does_not_save_here_is_never_asked_and_said_once(strata, saves_to):
    """Strata rewrote its run config without the key, or saves to a folder that is not the gate's."""
    where = str(strata.box.tmp / saves_to) if saves_to else ""
    model, = strata.models(strata.row(saves_to=where))
    model.ensure_up()

    assert _idle_stop(model) is True

    assert strata.calls() == []
    said: list[str] = []
    gate_resume.report_missing_setting([model.spec], said.append)
    assert len(said) == 1 and "slot_save_path" in said[0]


def test_a_game_at_the_idle_stop_means_no_save(strata, monkeypatch):
    model, = strata.models(strata.row())
    model.ensure_up()
    monkeypatch.setattr(video_memory, "_running_images", lambda: {"forzahorizon6"})

    assert _idle_stop(model) is True

    assert strata.calls() == []


def test_a_game_during_a_save_stops_the_model_without_waiting_for_it(strata, monkeypatch):
    monkeypatch.setattr(gate_resume, "LOOK_SECONDS", 0.2)
    strata.set(save_delay=20)
    model, = strata.models(strata.row())
    model.ensure_up()
    monkeypatch.setattr(video_memory, "_running_images",
                        lambda: {"forzahorizon6"} if "save chat.session" in strata.calls() else set())

    started = time.monotonic()
    assert _idle_stop(model) is True

    assert time.monotonic() - started < 10 and slot_state.read(gate_resume.RECORD) == {}


def test_a_game_taking_the_card_and_a_switch_to_the_other_model_save_nothing(strata):
    first, second = strata.models(strata.row("big"), strata.row("other"))
    first.ensure_up()
    second.ensure_up()  # stops the first
    second.give_up_card("forzahorizon6")

    assert strata.calls() == [] and not _file().exists()


def test_a_request_arriving_during_the_save_keeps_the_model_up(strata):
    strata.set(save_delay=2)
    model, = strata.models(strata.row())
    model.ensure_up()

    def arrive() -> None:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and "save chat.session" not in strata.calls():
            time.sleep(0.05)
        model.begin()

    client = threading.Thread(target=arrive)
    client.start()
    assert _idle_stop(model) is False
    client.join()
    model.end()

    assert strata.up == {"big"} and not _file().exists()


def test_a_stop_that_fails_does_not_write_the_conversation_again(strata, monkeypatch):
    model, = strata.models(strata.row())
    model.ensure_up()
    monkeypatch.setattr(model, "_stop", lambda: False)
    model.last_seen = time.monotonic() - 61

    assert model.stop_if_idle() is False and model.stop_if_idle() is False

    assert strata.slot_calls() == ["slots", "save"]


def _age(hours: float) -> None:
    record = slot_state.read(gate_resume.RECORD)
    record["saved_at"] = (slot_state.now() - timedelta(hours=hours)).isoformat()
    slot_state.write(gate_resume.RECORD, record)


def test_an_expired_conversation_is_deleted_and_not_given_back(strata):
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)
    gate_resume.sweep([model.spec])
    assert _file().exists()  # fresh: the sweep leaves it
    _age(13)

    gate_resume.sweep([model.spec])

    assert not _file().exists() and slot_state.read(gate_resume.RECORD) == {}
    model.ensure_up()
    assert "restore" not in strata.slot_calls()


def test_an_expired_conversation_found_at_the_start_is_not_restored(strata):
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)
    _age(13)

    model.ensure_up()

    assert "restore" not in strata.slot_calls() and not _file().exists()


def test_the_sweep_deletes_a_file_no_record_names_and_one_no_longer_asked_for(strata):
    model, = strata.models(strata.row())
    gate_resume.folder().mkdir(parents=True)
    (gate_resume.folder() / "half.tmp").write_bytes(b"x")
    gate_resume.sweep([model.spec])
    assert list(gate_resume.folder().iterdir()) == []

    model.ensure_up()
    _idle_stop(model)
    strata.run_config("big", "")  # the person takes the setting out
    gate_resume.sweep([model.spec])
    assert not _file().exists()


def test_a_conversation_waits_for_its_own_model(strata):
    first, second = strata.models(strata.row("big"), strata.row("other"))
    first.ensure_up()
    _idle_stop(first)

    second.ensure_up()

    assert _file().exists() and "restore" not in strata.slot_calls()


def test_stopping_the_gate_and_removing_it_delete_the_conversation(strata, monkeypatch):
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)
    assert gate.stop(model.specs).payload["ok"] and not _file().exists()

    model.ensure_up()
    _idle_stop(model)
    if os.name == "nt":  # the logon entry, and its removal, exist on Windows only
        monkeypatch.setenv("APPDATA", str(strata.box.tmp / "appdata"))
        gate_startup.uninstall(dry_run=True)
        assert _file().exists()
        gate_startup.uninstall()
        assert not _file().exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows inherits the profile's access list; POSIX modes do not apply")
def test_the_folder_is_private(strata):
    model, = strata.models(strata.row())
    model.ensure_up()
    _idle_stop(model)

    assert gate_resume.folder().stat().st_mode & 0o777 == 0o700


def test_the_switch_is_true_or_false_and_only_for_strata(strata):
    with pytest.raises(models_config.ModelsConfigError, match="true or false"):
        strata.declared(strata.row(resume="yes"))
    other = {**strata.box.llama_row("small"), "gate": {"port": strata.box.port(), "resume_chat": True}}
    with pytest.raises(models_config.ModelsConfigError, match="only with `engine: strata`"):
        strata.declared(other)
