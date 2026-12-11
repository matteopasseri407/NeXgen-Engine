"""Every sentence a reminder hook can emit, in both languages: short, one line, nothing to decode.

A person can read these in the chat, so the real scripts are run by node on each event of each
CLI and whatever they put on any channel is collected and measured. Node only, hidden.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from nexgen_core import i18n
from nexgen_core.processes import no_window_kwargs
from nexgen_core.save_reminders import REMINDER_SOURCES, ReminderSettings, config_text

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
NODE = shutil.which("node") or "node"
LANGUAGES = ("en", "it")
LIMIT = 140
#: A separator, a home shorthand or a file name with an extension: what a path looks like.
PATH_LIKE = re.compile(r"[/\\~]|\.(?:md|mjs|js|json|txt|py)\b")
CALL = json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}]}})
OPENCODE = """
const plugin = (await import(process.argv[1])).default;
const hooks = {}, said = [];
let ended;
const done = new Promise((resolve) => { ended = resolve; });
let counted;
const ready = new Promise((resolve) => { counted = resolve; });
await plugin.setup({
  session: { hook: async (n, f) => { hooks[n] = f; }, get: async () => ({}),
    instructions: { entry: { put: async (e) => said.push(e.value), remove: async () => {} } } },
  tool: { hook: async (n, f) => { hooks[n] = f; } },
  event: { subscribe: async function* () { await ready; yield { type: "session.idle", data: { sessionID: "s" } }; ended(); } },
});
const summary = { system: [] };
await hooks.compaction(summary);
said.push(...summary.system.map((part) => part.text));
for (let i = 0; i < 15; i++) await hooks["execute.after"]({ sessionID: "s", id: `c${i}`, tool: "shell", input: {} });
counted();
await done;
console.log(JSON.stringify(said));
process.exit(0);
"""


def _node(args: list[str], stdin: str = "") -> str:
    env = os.environ.copy()
    env.pop("ORCA_STRUCTURED_SESSION", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    done = subprocess.run(
        [NODE, *args], input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=60,
        check=False, env=env, **no_window_kwargs(),
    )
    assert done.returncode == 0 and not done.stderr, done.stderr
    return done.stdout


def _said(out: str) -> list[str]:
    """The sentences in one hook answer, whatever channel carries them; plain text is itself one."""
    if not out:
        return []
    if not out.startswith("{"):
        return [out.removesuffix("\n")]
    answer = json.loads(out)
    if "injectSteps" in answer:
        return [answer["injectSteps"][0]["systemMessage"]["systemMessage"]]
    if "hookSpecificOutput" in answer:  # the checkpoint puts a blank line between its two sentences
        return answer["hookSpecificOutput"]["additionalContext"].split("\n\n")
    return [answer.get("reason") or answer["systemMessage"]]


def _deploy(root: Path, name: str) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    for source in (*REMINDER_SOURCES, "claude-vault-checkpoint.mjs", "vault-briefing.txt"):
        shutil.copyfile(HOOKS / source, directory / source)
    shutil.copyfile(HOOKS / "opencode-save-reminder-plugin.mjs", directory / "index.mjs")
    sidecar = config_text(ReminderSettings(), root / f"{name}-state")
    (directory / "nexgen-save-reminder.config.json").write_text(sidecar, encoding="utf-8")
    return directory


def _every_event(root: Path) -> dict[str, list[str]]:
    """`{CLI and event: the sentences it emitted}`."""
    heard: dict[str, list[str]] = {}
    for cli in ("claude", "codex", "antigravity"):
        directory = _deploy(root, cli)

        def remind(event: str, session: str, calls: int, cli: str = cli, directory: Path = directory) -> list[str]:
            log = root / f"{cli}-{session}.jsonl"
            log.write_text((CALL + "\n") * calls, encoding="utf-8")
            payload = json.dumps({"session_id": session, "transcript_path": str(log)})
            return _said(_node([str(directory / "nexgen-save-reminder.mjs"), cli, event], payload))

        if cli != "antigravity":  # no compaction event there
            heard[f"{cli} precompact"] = remind("precompact", "summed", 1)
            heard[f"{cli} stop after summary"] = remind("stop", "summed", 1)
        heard[f"{cli} stop"] = remind("stop", "long", 40)
        if cli != "codex":  # no start hook there
            start = json.dumps({"hook_event_name": "SessionStart", "source": "compact"})
            heard[f"{cli} start"] = _said(_node([str(directory / "claude-vault-checkpoint.mjs"), cli], start))
    heard["dsh stop"] = _dsh_stop(root)
    plugin = _deploy(root, "opencode") / "index.mjs"
    heard["opencode compaction and end of turn"] = json.loads(
        _node(["--input-type=module", "-e", OPENCODE, plugin.as_uri()]))
    return heard


def _dsh_stop(root: Path) -> list[str]:
    directory = _deploy(root, "dsh")
    log = root / "sessions" / "project" / "s" / "session.v4.jsonl.zstd"
    log.parent.mkdir(parents=True)
    rows = '{"type":"tool/call","data":{"name":"bash","arguments":"{}"}}\n' * 40
    write = "const fs=require('fs');fs.writeFileSync(process.argv[1],require('zlib').zstdCompressSync(fs.readFileSync(0)))"
    _node(["-e", write, str(log)], rows)
    return _said(_node(
        [str(directory / "nexgen-save-reminder.mjs"), "dsh", "stop", str(root / "sessions")],
        json.dumps({"session_id": "s"})))


@pytest.fixture(scope="module")
def heard(tmp_path_factory) -> dict[str, dict[str, list[str]]]:
    before = i18n._language
    try:
        collected = {}
        for language in LANGUAGES:
            i18n.set_language(language)
            collected[language] = _every_event(tmp_path_factory.mktemp(language))
        return collected
    finally:
        i18n.set_language(before)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_event_says_one_short_plain_sentence(heard, language: str) -> None:
    wrong = []
    for event, sentences in heard[language].items():
        assert sentences, f"{event} said nothing: its text is missing"
        for text in sentences:
            if (len(text) > LIMIT or "\n" in text or "[" in text or "]" in text
                    or PATH_LIKE.search(text) or not text.startswith("NeXgen: ")):
                wrong.append((event, len(text), text))
    assert wrong == []


def test_the_english_copy_for_a_lone_script_is_the_same_sentence(heard) -> None:
    assert (HOOKS / "vault-briefing.txt").read_text(encoding="utf-8").strip() == heard["en"]["claude start"][0]


def test_no_sentence_is_missing_from_a_language(heard) -> None:
    english, italian = heard["en"], heard["it"]
    assert english.keys() == italian.keys()
    for event, sentences in english.items():
        assert len(sentences) == len(italian[event]), event
        assert not set(sentences) & set(italian[event]), f"{event} is not translated"
