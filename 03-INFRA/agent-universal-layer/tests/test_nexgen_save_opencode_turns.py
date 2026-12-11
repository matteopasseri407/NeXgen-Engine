"""OpenCode counts its tool calls and, at the end of a turn, notes an unsaved session and reminds it.

The deployed plugin run by node with a fake OpenCode context: its hook and event names are those of
the V2 plugin reference; no OpenCode is started.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from nexgen_core.processes import no_window_kwargs
from nexgen_core.runtimes.opencode import OpenCodeRuntime
from nexgen_core.save_reminders import ReminderSettings, hook_texts

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
NODE = shutil.which("node") or "node"

#: Plays a list of steps: ["calls", n], ["write", id], ["failed", id], ["end", event type].
DRIVER = """
const plugin = (await import(process.argv[1])).default;
const hooks = {}, said = [], queue = [];
let wake = () => {};
const ctx = {
  tool: { hook: async (name, run) => { hooks[name] = run; } },
  session: {
    hook: async (name, run) => { hooks[name] = run; },
    get: async ({ sessionID }) => (sessionID === "child" ? { parentID: "s" } : {}),
    instructions: { entry: {
      put: async (entry) => said.push(["put", entry.key, entry.value]),
      remove: async (entry) => said.push(["remove", entry.key]),
    } },
  },
  event: { subscribe: async function* () {
    while (true) {
      if (!queue.length) await new Promise((resolve) => { wake = resolve; });
      const item = queue.shift();
      if (!item) return;
      yield item.event;
      item.done();
    }
  } },
};
await plugin.setup(ctx);
const [session, steps, workdir] = [process.argv[2], JSON.parse(process.argv[3]), process.argv[4] || "/work/project"];
ctx.directory = workdir;
let n = 0;
const call = (tool, status, id) => hooks["execute.after"]({ sessionID: session, id, tool, status, input: {} });
for (const [kind, value] of steps) {
  if (kind === "calls") for (let i = 0; i < value; i++) await call("shell", "completed", `c${n++}`);
  if (kind === "write") await call("vault-library_append_note", "completed", value);
  if (kind === "failed") await call("vault-library_append_note", "error", value);
  if (kind === "compact") {
    const summary = { system: [] };
    await hooks.compaction(summary);
    for (const part of summary.system) said.push(["summary", part.text]);
  }
  if (kind === "end") await new Promise((done) => {
    queue.push({ event: { type: value, data: { sessionID: session }, location: { directory: workdir } }, done });
    wake();
  });
}
console.log(JSON.stringify(said));
process.exit(0);
"""


def _deploy(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    home, state = tmp_path / "home", tmp_path / "state"
    config = home / ".config" / "opencode" / "opencode.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AGENT_STATE_DIR", str(state))
    OpenCodeRuntime().install_save_reminders(home, HOOKS, ReminderSettings())
    return config.parent / "plugins" / "nexgen-save-reminder" / "index.mjs", state


def _play(plugin: Path, steps: list, session: str = "s", *, cwd: str = "", worker_env: str = "") -> list:
    env = os.environ.copy()
    env.pop("ORCA_STRUCTURED_SESSION", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    if worker_env:
        env[worker_env] = "synthetic-session"
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", DRIVER, plugin.as_uri(), session, json.dumps(steps), cwd],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False, env=env, **no_window_kwargs(),
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _entry(state: Path, session: str = "s") -> dict | None:
    path = state / "unsaved-sessions" / f"opencode-{session}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def test_a_turn_that_ends_past_the_threshold_is_noted_and_reminded(tmp_path, monkeypatch):
    plugin, state = _deploy(tmp_path, monkeypatch)
    said = _play(plugin, [["calls", 39], ["end", "session.idle"]])
    assert said == [] and _entry(state) is None
    # The count is kept on disk: another server process resumes it.
    said = _play(plugin, [["calls", 1], ["end", "session.execution.succeeded"], ["end", "session.idle"]])
    assert [(kind, key) for kind, key, *_ in said] == [("put", "nexgen-save-reminder")]
    assert "Vault" in said[0][2]
    assert _entry(state)["calls"] == 40 and _entry(state)["cwd"] == "/work/project"


def test_a_successful_write_closes_the_entry_and_takes_the_reminder_back(tmp_path, monkeypatch):
    plugin, state = _deploy(tmp_path, monkeypatch)
    said = _play(plugin, [["calls", 40], ["end", "session.idle"], ["failed", "w0"], ["write", "w1"], ["end", "session.idle"]])
    assert [item[0] for item in said] == ["put", "remove"]
    assert _entry(state) is None
    said = _play(plugin, [["calls", 40], ["end", "session.idle"]])
    assert [item[0] for item in said] == ["put"] and _entry(state)["calls"] == 40


def test_a_subagent_session_is_not_noted(tmp_path, monkeypatch):
    plugin, state = _deploy(tmp_path, monkeypatch)
    assert _play(plugin, [["calls", 45], ["end", "session.idle"]], "child") == []
    assert _entry(state, "child") is None


@pytest.mark.parametrize("marker", ["ORCA_STRUCTURED_SESSION", "ORCA_AGENT_SESSION_ID"])
def test_an_orca_chat_that_is_not_a_bot_home_gets_the_summary_and_end_reminders(tmp_path, monkeypatch, marker):
    """Orca sets these markers in every chat it opens, so they do not single out a worker."""
    plugin, state = _deploy(tmp_path, monkeypatch)
    said = _play(plugin, [["calls", 45], ["compact", ""], ["end", "session.idle"]], worker_env=marker)
    assert [item[0] for item in said] == ["summary", "put"]
    assert said[0][1] == hook_texts()["summary"]
    assert _entry(state)["calls"] == 45


def test_a_bot_home_gets_no_compaction_or_end_reminder(tmp_path, monkeypatch):
    plugin, state = _deploy(tmp_path, monkeypatch)
    bot = tmp_path / "bots" / "Wanderer"
    bot.mkdir(parents=True)
    (bot / "bot.json").write_text('{"name":"Wanderer"}', encoding="utf-8")
    (bot / "SOUL.md").write_text("# Wanderer", encoding="utf-8")
    assert _play(plugin, [["calls", 45], ["compact", ""], ["end", "session.idle"]], cwd=str(bot)) == []
    assert _entry(state) is None


def test_the_list_says_where_a_log_that_is_no_file_lives(tmp_path, monkeypatch, capsys):
    from nexgen_core import i18n
    from nexgen_core.cli import main

    plugin, _state = _deploy(tmp_path, monkeypatch)
    _play(plugin, [["calls", 40], ["end", "session.idle"]])
    i18n.set_language("en")
    try:
        assert main(["vault", "unsaved"]) == 0
    finally:
        i18n.set_language(None)
    assert "kept by opencode itself, session s" in capsys.readouterr().out
