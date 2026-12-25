"""DeepSeek Harness carries the save reminders where a profile has its optional hook bridge.

A fake harness: the app's footprint, profile patches, and for the bridge only the files `dsh plugin add` leaves.
The reminder script is the real one run by node.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from conftest import REAL_VAULT
from nexgen_core import i18n
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.plan import build_sync_plan
from nexgen_core.runtimes.base import GuardrailError
from nexgen_core.runtimes.dsh import DshRuntime
from nexgen_core.save_reminders import ReminderSettings, hook_texts

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"
ON = ReminderSettings(enabled=True, threshold=2)
OFF = ReminderSettings(enabled=False, threshold=2, cleanup=False)
NODE = shutil.which("node") or "node"
#: Node is started without a window: a test never flashes a terminal on the person's screen.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OWN_LAYER = "# the person's own layer\n- id: theirs\n  config:\n    kept: true\n"


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.delenv("DSH_HOME", raising=False)
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _profile(home: Path, name: str, bridge: bool = False) -> Path:
    root = home / ".dsh" / "profiles" / name
    root.mkdir(parents=True)
    (home / ".dsh" / ".anonymous-user-id").write_text("anon\n", encoding="utf-8")
    patch = root / "cordis.patch.yml"
    patch.write_text(OWN_LAYER, encoding="utf-8")
    if bridge:
        for name in ("dsh-hooks-claude-code", "dsh-hook-protocol"):
            package = root / "node_modules" / "@deepseek-ai" / name
            package.mkdir(parents=True)
            (package / "package.json").write_text("{}", encoding="utf-8")
    return patch


def _plan_lines(sandbox) -> tuple[list[str], list[str]]:
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()
    return (
        [line for line in payload["not_checked"] if line.startswith("[save reminders] dsh:")],
        [line for line in payload["planned_actions"] if line.startswith("[save reminders] dsh:")],
    )


def test_without_the_bridge_nothing_is_written_and_the_doctor_stays_quiet(tmp_path: Path):
    patch = _profile(tmp_path, "headless")

    assert DshRuntime().install_save_reminders(tmp_path, HOOKS, ON) is None

    assert patch.read_text(encoding="utf-8") == OWN_LAYER
    assert not (tmp_path / ".dsh" / "nexgen-hooks").exists()
    assert not list(patch.parent.glob("*.bak*"))
    assert "save_reminders.dsh" not in [o.id for o in check_save_reminders(tmp_path, tmp_path / "vault")]


def test_only_the_profile_with_the_bridge_is_linked_and_twice_changes_nothing(tmp_path: Path):
    wired = _profile(tmp_path, "headless", bridge=True)
    bare = _profile(tmp_path, "acp")
    runtime = DshRuntime()

    assert runtime.install_save_reminders(tmp_path, HOOKS, ON) == "dsh: save reminders linked in profiles headless"
    first = wired.read_text(encoding="utf-8")

    assert first.startswith("# the person's own layer\n")
    entries = yaml.safe_load(first)
    assert entries[0] == {"id": "theirs", "config": {"kept": True}}
    row = entries[1]["insert"][0]
    assert row["id"] == "nexgen-save-reminder"
    assert row["name"] == "@deepseek-ai/dsh-hooks-claude-code"
    hooks = json.loads(Path(row["config"]["configPath"]).read_text(encoding="utf-8"))["hooks"]
    assert sorted(hooks) == ["SessionStart", "Stop"]
    assert bare.read_text(encoding="utf-8") == OWN_LAYER
    assert runtime.save_reminder_events(tmp_path) == ("SessionStart", "Stop")
    assert runtime.install_save_reminders(tmp_path, HOOKS, ON) is None
    assert wired.read_text(encoding="utf-8") == first


@pytest.mark.parametrize("how", ["switch off", "package removed"])
def test_the_row_and_the_files_are_taken_back(tmp_path: Path, how: str):
    patch = _profile(tmp_path, "headless", bridge=True)
    runtime = DshRuntime()
    runtime.install_save_reminders(tmp_path, HOOKS, ON)
    if how == "package removed":
        shutil.rmtree(patch.parent / "node_modules")

    note = runtime.install_save_reminders(tmp_path, HOOKS, OFF if how == "switch off" else ON)

    assert note == "dsh: save reminders removed in profiles headless"
    assert yaml.safe_load(patch.read_text(encoding="utf-8")) == [{"id": "theirs", "config": {"kept": True}}]
    assert not list((tmp_path / ".dsh" / "nexgen-hooks").iterdir())
    assert runtime.save_reminder_events(tmp_path) == ()


def test_the_plan_says_the_truth_profile_by_profile(sandbox):
    _profile(sandbox.home, "headless", bridge=True)
    _profile(sandbox.home, "acp")

    gaps, actions = _plan_lines(sandbox)

    assert actions == ["[save reminders] dsh: would link them in profiles headless"]
    assert "not linked yet in headless" in gaps[0] and "no hook bridge in acp" in gaps[0]
    assert "dsh plugin --profile <name> add @deepseek-ai/dsh-hooks-claude-code@" in gaps[0]

    DshRuntime().install_save_reminders(sandbox.home, HOOKS, ON)
    gaps, actions = _plan_lines(sandbox)

    assert actions == []
    assert "linked in headless" in gaps[0] and "not linked yet" not in gaps[0]


def test_an_unreadable_patch_is_refused_by_name_and_never_breaks_the_plan(sandbox):
    patch = _profile(sandbox.home, "headless", bridge=True)
    patch.write_text("[unclosed" + chr(10), encoding="utf-8")

    with pytest.raises(GuardrailError, match="not a readable patch list"):
        DshRuntime().install_save_reminders(sandbox.home, HOOKS, ON)
    gaps, _actions = _plan_lines(sandbox)

    assert "not linked yet in headless" in gaps[0]
    assert patch.read_text(encoding="utf-8") == "[unclosed" + chr(10)


def _hook(tmp_path: Path, event: str, payload: dict, *, worker_env: str = "") -> str:
    """Runs the command the bridge would run for `event`, exactly as the hook file spells it."""
    hooks = json.loads((tmp_path / ".dsh" / "nexgen-hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    argv = shlex.split(hooks[event][0]["hooks"][0]["command"])
    env = os.environ.copy()
    env.pop("ORCA_STRUCTURED_SESSION", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    if worker_env:
        env[worker_env] = "synthetic-session"
    done = subprocess.run(
        [NODE, *argv[1:]], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
        timeout=60, check=False, creationflags=NO_WINDOW, env=env,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def _log(tmp_path: Path, session: str, events: list[dict]) -> None:
    """A session log as the harness 0.2.2 writes it: JSON lines, zstd frames appended one after another."""
    folder = tmp_path / ".dsh" / "sessions" / "--some-project--" / session
    folder.mkdir(parents=True, exist_ok=True)
    script = (
        "const z=require('zlib'),fs=require('fs');"
        "for(const e of JSON.parse(fs.readFileSync(0,'utf8')))"
        "fs.appendFileSync(process.argv[1],z.zstdCompressSync(JSON.stringify(e)+'\\n'));"
    )
    subprocess.run(
        [NODE, "-e", script, str(folder / "session.v4.jsonl.zstd")], input=json.dumps(events),
        text=True, encoding="utf-8", timeout=60, check=True, creationflags=NO_WINDOW,
    )


def _call(name: str) -> dict:
    return {"type": "tool/call", "seq": 1, "data": {"name": name, "arguments": "{}"}}


REMINDED = {"type": "user/message", "data": {
    "source": {"kind": "hooks-claude-code"}, "content": "This session wrote nothing to the Vault"}}


@pytest.mark.parametrize(("events", "reminded"), [
    ([_call("bash")], False),
    ([_call("bash"), _call("bash")], True),
    ([_call("bash"), _call("mcp__vault-library__append_note")], False),
    ([_call("bash"), _call("bash"), REMINDED], False),
    ([_call("bash"), _call("bash"), REMINDED, *[_call("bash")] * 39], False),
    ([_call("bash"), _call("bash"), REMINDED, *[_call("bash")] * 40], True),
])
def test_the_end_of_a_session_is_reminded_from_its_own_log(tmp_path: Path, events: list[dict], reminded: bool):
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)
    _log(tmp_path, "s1", events)

    out = _hook(tmp_path, "Stop", {"session_id": "s1", "transcript_path": "", "stop_hook_active": False})

    assert (json.loads(out)["decision"] == "block") if reminded else (out == "")


@pytest.mark.parametrize("marker", ["ORCA_STRUCTURED_SESSION", "ORCA_AGENT_SESSION_ID"])
def test_an_orca_chat_that_is_not_a_bot_home_gets_the_reminder(tmp_path: Path, marker: str):
    """Orca sets these markers in every chat it opens, so they do not single out a worker."""
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)
    _log(tmp_path, "chat", [_call("bash")] * 40)

    assert json.loads(_hook(tmp_path, "Stop", {"session_id": "chat"}, worker_env=marker))["decision"] == "block"


def test_a_bot_home_gets_no_reminder(tmp_path: Path):
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)
    _log(tmp_path, "bot", [_call("bash")] * 40)
    bot = tmp_path / "bots" / "Wanderer"
    bot.mkdir(parents=True)
    (bot / "bot.json").write_text('{"name":"Wanderer"}', encoding="utf-8")
    (bot / "SOUL.md").write_text("# Wanderer", encoding="utf-8")

    assert _hook(tmp_path, "Stop", {"session_id": "bot", "cwd": str(bot)}) == ""


def test_the_reminder_the_log_already_holds_is_the_one_said_today(tmp_path: Path):
    """`REMINDED` above is the sentence an older engine gave; this is the one the sidecar carries."""
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)
    said = {"type": "user/message", "data": {"source": {"kind": "hooks-claude-code"}, "content": hook_texts()["stop"]}}
    _log(tmp_path, "s1", [_call("bash"), _call("bash"), said])

    assert _hook(tmp_path, "Stop", {"session_id": "s1", "transcript_path": "", "stop_hook_active": False}) == ""


def test_a_node_that_reads_one_zstd_frame_per_call_still_sees_the_whole_log(tmp_path: Path, monkeypatch):
    """Node 22, stood in for on any Node: each call answers for the first frame only."""
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)
    _log(tmp_path, "s1", [_call("bash"), _call("bash")])
    one_frame = tmp_path / "one-frame.cjs"
    one_frame.write_text(
        "const zlib=require('zlib'),real=zlib.zstdDecompressSync;"
        "zlib.zstdDecompressSync=(data,options)=>{const next=data.indexOf(Buffer.from('28b52ffd','hex'),4);"
        "return real(next<0?data:data.subarray(0,next),options);};"
        "require('module').syncBuiltinESMExports();", encoding="utf-8")
    monkeypatch.setenv("NODE_OPTIONS", f'--require "{one_frame.as_posix()}"')

    out = _hook(tmp_path, "Stop", {"session_id": "s1", "transcript_path": "", "stop_hook_active": False})

    assert out and json.loads(out)["decision"] == "block"


def test_a_bridge_without_the_library_it_imports_is_not_linked(tmp_path: Path):
    patch = _profile(tmp_path, "headless", bridge=True)
    shutil.rmtree(patch.parent / "node_modules" / "@deepseek-ai" / "dsh-hook-protocol")

    assert DshRuntime().install_save_reminders(tmp_path, HOOKS, ON) is None
    assert patch.read_text(encoding="utf-8") == OWN_LAYER


def test_a_resumed_session_is_briefed_in_the_shape_the_bridge_reads(tmp_path: Path):
    _profile(tmp_path, "headless", bridge=True)
    DshRuntime().install_save_reminders(tmp_path, HOOKS, ON)

    out = _hook(tmp_path, "SessionStart", {"hook_event_name": "SessionStart", "source": "resume"})

    answer = json.loads(out)["hookSpecificOutput"]
    assert answer["hookEventName"] == "SessionStart" and "Vault" in answer["additionalContext"]
