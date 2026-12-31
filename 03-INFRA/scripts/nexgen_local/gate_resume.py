"""The conversation a Strata model holds, kept on disk across one idle stop.

One job: save it before the gate stops an idle model and give it back after the next start, through
Strata's own slot API. Off unless the entry's gate says `resume_chat: true`. Every failure ends as
things go without it, the model reading the conversation again, and nothing is raised at the caller.

Strata writes only where its run config says (`slot_save_path`), and only this module's own folder is
accepted there: the file holds the conversation, so whatever lies in that folder is deleted here.
"""
from __future__ import annotations

import http.client
import json
import os
import shutil
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from nexgen_core.files import secure_artifact
from nexgen_core.i18n import t

from . import own_config, slot_state, strata_engine
from .models_config import ModelSpec

#: The one saved conversation of this computer, and the record that says whose it is and since when.
FILE_NAME = "chat.session"
RECORD = "resume.json"
#: A shorter conversation is read again in a few seconds: it is not worth writing.
MIN_TOKENS = 20_000
#: Nothing is written on a disk with less free space than this.
MIN_FREE_BYTES = 10 * 1024**3
#: A saved conversation older than this is deleted, not given back.
EXPIRY = timedelta(hours=12)
#: The longest the gate waits for a save before stopping the model, and for a restore before passing the request on.
SAVE_SECONDS = 30.0
RESTORE_SECONDS = 10.0
ASK_SECONDS = 2.0
#: How often a wait looks whether something else wants the card.
LOOK_SECONDS = 2.0

#: One save, restore or sweep at a time; whoever finds it taken goes on without.
_BUSY = threading.Lock()
_FAILURES = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, http.client.HTTPException)


def folder() -> Path:
    """Where the saved conversation lies: the value Strata's `slot_save_path` must have."""
    return slot_state.directory() / "chat"


def wanted(spec: ModelSpec) -> bool:
    """Whether the declaration asks to keep this model's conversation."""
    return bool(spec.gate and spec.gate.resume_chat and spec.engine == strata_engine.ENGINE)


def configured(spec: ModelSpec) -> bool:
    """Whether it is asked for and Strata's run config saves into our folder, read again each time."""
    if not wanted(spec):
        return False
    saves_to = own_config.strata_slot_dir(spec.profile)
    return bool(saves_to) and os.path.normcase(os.path.normpath(saves_to)) == os.path.normcase(os.path.normpath(folder()))


def _ask(spec: ModelSpec, method: str, path: str, body: dict | None = None, seconds: float = ASK_SECONDS) -> object:
    """One call to the model's own server; `OSError` with its reason when it does not say 200."""
    headers = {"Content-Type": "application/json"}
    key = own_config.strata_key(spec.profile) or os.environ.get(spec.api_key_env, "")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    connection = http.client.HTTPConnection("127.0.0.1", spec.port, timeout=seconds)
    try:
        connection.request(method, path, body=None if body is None else json.dumps(body).encode(), headers=headers)
        reply = connection.getresponse()
        data = reply.read(100_000)
        if reply.status != 200:
            raise OSError(f"HTTP {reply.status} {data.decode('utf-8', 'replace')[:200]}")
        return json.loads(data)
    finally:
        connection.close()


def _slot_call(spec: ModelSpec, action: str, seconds: float, abandon: Callable[[], bool]) -> str:
    """Ask for a save or a restore and wait at most `seconds`, looking at `abandon`; "" when it was done."""
    problem = [t("no answer in {seconds} seconds", seconds=int(seconds))]

    def post() -> None:
        try:
            _ask(spec, "POST", f"/slots/0?action={action}", {"filename": FILE_NAME}, seconds)
            problem[0] = ""
        except _FAILURES as exc:  # nexgen: allow reason="the reason goes to the gate log and the chat is read again"
            problem[0] = str(exc) or type(exc).__name__

    worker = threading.Thread(target=post, daemon=True)
    worker.start()
    deadline = time.monotonic() + seconds
    while worker.is_alive() and time.monotonic() < deadline:
        worker.join(max(0.0, min(LOOK_SECONDS, deadline - time.monotonic())))
        if worker.is_alive() and abandon():
            return t("the video card is wanted by something else")
    return problem[0]


def _tokens(spec: ModelSpec) -> int:
    """The length of the conversation the model holds; 0 while it is answering someone."""
    slot = _ask(spec, "GET", "/slots")[0]  # type: ignore[index]
    return 0 if slot.get("is_processing") else int(slot.get("n_prompt_tokens") or 0)


def _delete() -> None:
    slot_state.forget(RECORD)
    for path in folder().glob("*"):
        try:
            path.unlink(missing_ok=True)
        except OSError:  # nexgen: allow reason="Strata still holds the file: the next sweep, 30 seconds on, deletes it"
            pass


def discard(name: str = "") -> None:
    """Delete the saved conversation; with `name`, only when it is not another model's."""
    if name and slot_state.read(RECORD).get("model", name) != name:
        return
    _delete()


def _fresh(record: dict) -> bool:
    try:
        saved_at = datetime.fromisoformat(record["saved_at"])
        return slot_state.now() - saved_at < EXPIRY
    except (KeyError, ValueError, TypeError):  # nexgen: allow reason="a record that cannot say its age is an expired one"
        return False


def _save(spec: ModelSpec, abandon: Callable[[], bool]) -> None:
    tokens = _tokens(spec)
    discard(spec.name)  # whatever was saved for this model is older than what it holds now
    if tokens < MIN_TOKENS:
        return
    secure_artifact(folder())
    if shutil.disk_usage(folder()).free < MIN_FREE_BYTES:
        print(t("{name}: conversation not saved, the disk is almost full", name=spec.name), flush=True)
        return
    _delete()  # one saved conversation on this computer, whoever it belonged to
    started = time.monotonic()
    problem = _slot_call(spec, "save", SAVE_SECONDS, abandon)
    if problem:
        _delete()
        print(t("{name}: conversation not saved ({reason})", name=spec.name, reason=problem), flush=True)
        return
    slot_state.write(RECORD, {"model": spec.name, "saved_at": slot_state.now().isoformat(timespec="seconds")})
    print(t("{name}: conversation saved ({tokens} tokens, {seconds} s)",
            name=spec.name, tokens=tokens, seconds=round(time.monotonic() - started, 1)), flush=True)


def save(spec: ModelSpec, abandon: Callable[[], bool]) -> None:
    """Before an idle stop: write the conversation to disk when it is long enough to be worth it."""
    if not configured(spec) or abandon() or not _BUSY.acquire(blocking=False):
        return
    try:
        _save(spec, abandon)
    except _FAILURES as exc:  # nexgen: allow reason="whatever goes wrong here, the model stops as it always did"
        print(t("{name}: conversation not saved ({reason})", name=spec.name, reason=exc), flush=True)
    finally:
        _BUSY.release()


def _restore(spec: ModelSpec, abandon: Callable[[], bool]) -> None:
    record = slot_state.read(RECORD)
    if record.get("model") != spec.name:
        return  # nothing saved, or another model's: it waits for that one
    try:
        if not (_fresh(record) and (folder() / FILE_NAME).is_file() and configured(spec)):
            return
        started = time.monotonic()
        problem = _slot_call(spec, "restore", RESTORE_SECONDS, abandon)
        if problem:
            print(t("{name}: conversation not restored ({reason})", name=spec.name, reason=problem), flush=True)
        else:
            print(t("{name}: conversation restored ({seconds} s)",
                    name=spec.name, seconds=round(time.monotonic() - started, 1)), flush=True)
    finally:
        _delete()  # given back or refused, it is not kept


def restore(spec: ModelSpec, abandon: Callable[[], bool]) -> None:
    """After a start, before the first request: give the model the conversation saved for it."""
    if not _BUSY.acquire(blocking=False):
        return
    try:
        _restore(spec, abandon)
    except _FAILURES as exc:  # nexgen: allow reason="whatever goes wrong here, the request is passed on as always"
        print(t("{name}: conversation not restored ({reason})", name=spec.name, reason=exc), flush=True)
    finally:
        _BUSY.release()


def sweep(specs: list[ModelSpec]) -> None:
    """Delete what may not stay: expired, half written, or of a model that no longer asks for it."""
    if not _BUSY.acquire(blocking=False):
        return
    try:
        record = slot_state.read(RECORD)
        if not (_fresh(record) and any(spec.name == record.get("model") and configured(spec) for spec in specs)):
            _delete()
    finally:
        _BUSY.release()


def report_missing_setting(specs: list[ModelSpec], say: Callable[[str], object]) -> None:
    """At the gate's start: name a model that asks for it while Strata is not set to save here."""
    for spec in specs:
        if wanted(spec) and not configured(spec):
            say(t("{name}: resume_chat is on but the Strata run config does not have slot_save_path set to {folder}",
                  name=spec.name, folder=folder()))
