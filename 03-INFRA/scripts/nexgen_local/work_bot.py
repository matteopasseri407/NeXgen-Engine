"""The local model's bot, as `nexgen local work` talks to it: one message to its main chat, one answer.

One job: send a turn through Orca (a `handoff`, so no reply wakes the sender and no chat is ever opened) and
read what the model did from OpenCode's database, read-only. Before the first message the bot's folder must
deny it a terminal and subagents: the commands of a job are run by the engine, never by the model.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from nexgen_core import local_chat
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.processes import no_window_kwargs, windows_command_argv

from .work_list import WorkError

#: Permissions a bot must deny outright to be given work.
FORBIDDEN = {"shell": ("shell", "bash"), "subagent": ("task", "subagent")}
SEND_SECONDS = 120
#: Characters cmd.exe reads as its own when Orca is a batch file: taken out of the subject and the name.
_CMD_SPECIAL = str.maketrans("", "", '"&|<>^%!\r\n')
POLL_SECONDS = 5


@dataclass
class Reply:
    text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""


def _denies(rules: list, names: tuple[str, ...]) -> bool:
    """OpenCode's rule: the last one that matches wins. Any later allow, however narrow, counts as open."""
    denied = False
    for rule in rules:
        if not isinstance(rule, dict) or rule.get("action") not in (*names, "*"):
            continue
        if rule.get("effect") != "deny":
            denied = False
        elif rule.get("resource", "*") == "*":
            denied = True
    return denied


def check_bot(name: str) -> None:
    """Refuse a bot that is missing, not on OpenCode, or able to run commands."""
    for file in sorted((resolve_home() / ".orca" / "bots").glob("*/bot.json")):
        card = local_chat.read_config(file)
        if str(card.get("name", "")).casefold() != name.casefold():
            continue
        folder = file.parent
        if card.get("agent") != "opencode":
            raise WorkError("bot_unfit", t("The bot {name} does not run on OpenCode: its answers cannot be read", name=name))
        config = local_chat.read_config(folder / local_chat.LOCK) or local_chat.read_config(folder / "opencode.json")
        agent = (config.get("agents") or {}).get(config.get("default_agent")) or {}
        rules = [*(config.get("permissions") or []), *(agent.get("permissions") or [])]
        open_to = [label for label, names in FORBIDDEN.items() if not _denies(rules, names)]
        if open_to:
            raise WorkError("bot_has_terminal", t(
                "The bot {name} is not denied: {names}. Add the deny rules to {path} (docs/local-models.md)",
                name=name, names=", ".join(open_to), path=folder / local_chat.LOCK))
        return
    raise WorkError("no_bot", t("There is no Orca bot named {name} on this computer", name=name))


def _send(bot: str, title: str, body: str) -> None:
    """One handoff to the bot's main chat. The body goes through a file: Orca is a batch file on Windows."""
    orca = os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca-ide") or shutil.which("orca")
    if not orca:
        raise WorkError("no_orca", t("The Orca CLI was not found"))
    handle, path = tempfile.mkstemp(suffix=".md", prefix="nexgen-work-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(body)
        done = subprocess.run(
            windows_command_argv([orca, "orchestration", "send", "--to", f"bot:{bot.translate(_CMD_SPECIAL)}", "--type",
                                  "handoff", "--subject", title.translate(_CMD_SPECIAL), "--body-file", path, "--json"]),
            capture_output=True, encoding="utf-8", errors="replace", timeout=SEND_SECONDS,
            stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorkError("send_failed", t("The message did not leave: {error}", error=exc)) from exc
    finally:
        Path(path).unlink(missing_ok=True)
    if done.returncode != 0:
        raise WorkError("send_failed", t("The message did not leave: {error}",
                                         error=(done.stdout + done.stderr).strip()[:300]))


def database() -> Path:
    return resolve_home() / ".local" / "share" / "opencode" / "opencode.db"


def read_turn(mark: str, since_ms: int, path: Path | None = None) -> Reply | None:
    """What followed the message holding `mark`, once the turn has ended; None until then."""
    path = path or database()
    if not path.is_file():
        return None
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
        asked = db.execute(
            "SELECT session_id, seq FROM session_message WHERE type = 'user' AND time_created >= ? "
            "AND instr(data, ?) > 0 ORDER BY time_created DESC LIMIT 1", (since_ms, mark)).fetchone()
        if not asked:
            return None
        rows = db.execute("SELECT id, type, data FROM session_message WHERE session_id = ? AND seq > ? ORDER BY seq",
                          asked).fetchall()
        kinds = [row[1] for row in rows]
        rows = rows[:kinds.index("user")] if "user" in kinds else rows
        if "idle" not in (row[1] for row in rows):
            return None
        reply, texts = Reply(), []
        for message, kind, data in rows:
            if kind != "assistant":
                continue
            texts += [json.loads(part)["text"] for (part,) in db.execute(
                "SELECT data FROM session_part WHERE message_id = ? AND type = 'text' ORDER BY ordinal", (message,))]
            answer = json.loads(data)
            tokens = answer.get("tokens") or {}
            reply.tokens_in += tokens.get("input", 0) + (tokens.get("cache") or {}).get("read", 0)
            reply.tokens_out += tokens.get("output", 0) + tokens.get("reasoning", 0)
            reply.model = (answer.get("model") or {}).get("id") or reply.model
        reply.text = "\n".join(texts).strip()
        return reply


def ask(bot: str, title: str, message: str, seconds: float, send: Callable = _send,
        read: Callable = read_turn) -> Reply:
    """Send one turn and wait for its end. No answer in time stops the run: the model may still be writing."""
    mark = f"nexgen-work-{uuid.uuid4().hex}"
    since = int(time.time() * 1000) - 60_000
    send(bot, title[:100], f"{message}\n\n[{mark}]")
    deadline = time.monotonic() + seconds
    while True:
        try:
            reply = read(mark, since)
        except (sqlite3.Error, ValueError, KeyError) as exc:
            raise WorkError("unreadable_answer", t("OpenCode's database cannot be read: {error}", error=exc)) from exc
        if reply is not None:
            return reply
        if time.monotonic() >= deadline:
            raise WorkError("no_answer", t("The bot did not finish its turn in time: check its chat"))
        time.sleep(POLL_SECONDS)
