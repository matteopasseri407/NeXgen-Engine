"""The local model's bot, as `nexgen local work` talks to it: one message to its main chat, one answer.

One job: before the first message, refuse a bot that could run commands (the commands of a job are run by the
engine, never by the model); then send a turn into its Home Chat with Orca's own `agent send`, `agent wait` and
`agent read`, so no chat is ever opened and no mail reaches the sender. Only the token counts, which Orca does
not give, are read from OpenCode's database, read-only.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from nexgen_core import local_chat
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.processes import no_window_kwargs

from .work_list import WorkError

#: Permissions a bot must deny outright to be given work.
FORBIDDEN = {"shell": ("shell", "bash"), "subagent": ("task", "subagent")}
ADDRESS = "orca_session_id:"
CALL_SECONDS = 120
#: The longest one `orca agent wait` may last; a turn is waited for in slices of this.
WAIT_SECONDS = 600
#: A Windows command line holds about this much.
MESSAGE_CHARS = 30_000


@dataclass
class Reply:
    """What a turn gave back; tokens are None when OpenCode's database could not be asked."""

    text: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None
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


def check_bot(name: str) -> Path:
    """The folder of this bot; refuses one that is missing, not on OpenCode, or able to run commands."""
    for file in sorted((resolve_home() / ".orca" / "bots").glob("*/bot.json")):
        card = local_chat.read_config(file)
        if str(card.get("name", "")).casefold() != name.casefold():
            continue
        folder = file.parent
        if card.get("agent") != "opencode":
            raise WorkError("bot_unfit", t("The bot {name} does not run on OpenCode: its permissions cannot be checked",
                                           name=name))
        config = local_chat.read_config(folder / local_chat.LOCK) or local_chat.read_config(folder / "opencode.json")
        agent = (config.get("agents") or {}).get(config.get("default_agent")) or {}
        rules = [*(config.get("permissions") or []), *(agent.get("permissions") or [])]
        open_to = [label for label, names in FORBIDDEN.items() if not _denies(rules, names)]
        if open_to:
            raise WorkError("bot_has_terminal", t(
                "The bot {name} is not denied: {names}. Add the deny rules to {path} (docs/local-models.md)",
                name=name, names=", ".join(open_to), path=folder / local_chat.LOCK))
        return folder
    raise WorkError("no_bot", t("There is no Orca bot named {name} on this computer", name=name))


def _orca(*args: str, seconds: float = CALL_SECONDS) -> dict:
    """One Orca command, its `result`. The native launcher is used: the batch shim cuts a message at a newline."""
    orca = os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca-ide") or shutil.which("orca")
    if not orca:
        raise WorkError("no_orca", t("The Orca CLI was not found"))
    native = Path(orca).with_suffix(".exe")
    if orca.lower().endswith(".cmd") and native.is_file():
        orca = str(native)
    try:
        done = subprocess.run([orca, *args, "--json"], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=seconds, stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
        answer = json.loads(done.stdout)
        if answer.get("ok") is False:
            raise ValueError((answer.get("error") or {}).get("message") or "refused")
        return answer["result"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise WorkError("orca_failed", t("`orca {verb}` failed: {error}", verb=" ".join(args[:2]),
                                         error=str(exc)[:300])) from exc


def home_chat(bot: str, orca: Callable = _orca) -> str:
    """The session id of the bot's main chat. A closed one takes no message, and none is ever created here."""
    for chat in orca("bot", "chats", "--bot", bot).get("chats", []):
        if chat.get("home") and chat.get("homeOf", "owner") == "owner" and not chat.get("closed"):
            return ADDRESS + chat["id"]
    raise WorkError("no_chat", t("The bot {name} has no open Home Chat: open it in Orca", name=bot))


def database() -> Path:
    return resolve_home() / ".local" / "share" / "opencode" / "opencode.db"


def spent(folder: Path, since_ms: int, path: Path | None = None) -> tuple[int | None, int | None, str]:
    """Tokens read and written, and the model, by the answers in this bot's folder since `since_ms`."""
    path = path or database()
    if not path.is_file():
        return None, None, ""
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
            rows = db.execute(
                "SELECT m.data FROM session_message AS m JOIN session_v2 AS s ON s.id = m.session_id WHERE "
                "lower(replace(s.directory, char(92), '/')) = ? AND m.type = 'assistant' AND m.time_created >= ? "
                "ORDER BY m.time_created", (folder.as_posix().lower(), since_ms)).fetchall()
        answers = [json.loads(data) for (data,) in rows]
    except (sqlite3.Error, ValueError):  # nexgen: allow reason="another OpenCode layout: the counts are unknown, and recorded as such"
        return None, None, ""
    if not answers:
        return None, None, ""
    tokens = [answer.get("tokens") or {} for answer in answers]
    return (sum(row.get("input", 0) + (row.get("cache") or {}).get("read", 0) for row in tokens),
            sum(row.get("output", 0) + row.get("reasoning", 0) for row in tokens),
            (answers[-1].get("model") or {}).get("id", ""))


def ask(bot: str, folder: Path, message: str, seconds: float, orca: Callable = _orca) -> Reply:
    """Send one turn to the Home Chat and wait for its end. No end in time stops the run: it may still write."""
    if len(message) > MESSAGE_CHARS:
        raise WorkError("message_too_long", t("The message is too long: shorten the instruction of the job"))
    chat = home_chat(bot, orca)
    since = int(time.time() * 1000)
    receipt = orca("agent", "send", chat, message).get("receipt") or {}
    if not receipt.get("requestId"):
        raise WorkError("orca_failed", t("`orca {verb}` failed: {error}", verb="agent send", error="no request id"))
    deadline = time.monotonic() + seconds
    while True:
        left = max(1, int(min(WAIT_SECONDS, deadline - time.monotonic())))
        turn = orca("agent", "wait", receipt["requestId"], "--timeout", str(left), seconds=left + 60)
        if turn.get("status") != "timed_out":
            break
        if time.monotonic() >= deadline:
            raise WorkError("no_answer", t("The bot did not finish its turn in time: check its chat"))
    if turn.get("status") != "done" or turn.get("outcome") != "success":
        raise WorkError("turn_failed", t("The bot's turn did not succeed ({outcome}): check its chat",
                                         outcome=turn.get("outcome") or turn.get("status")))
    said = [entry.get("text", "") for entry in orca("agent", "read", chat, "--limit", "20").get("entries", [])
            if entry.get("kind") == "message" and entry.get("role") == "assistant"]
    return Reply(said[-1].strip() if said else "", *spent(folder, since))
