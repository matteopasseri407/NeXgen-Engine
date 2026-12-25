"""Codex adapter: the PreToolUse guardrail hook in ~/.codex/hooks.json, and its trust state.

Codex runs a non-managed hook only after a person has reviewed and accepted that exact hook
definition in `/hooks`; it stores the acceptance as a hash under `[hooks.state]` in its own
config.toml and skips a new or changed hook until then
(developers.openai.com/codex/hooks, "Review and trust hooks"). So this adapter writes the hook
and then tells the truth about whether Codex will run it: the registration says the engine did
its part, `guardrail_trust` says whether Codex accepted it. Writing `trusted_hash` here would be
consent nobody gave -- there is no such code, and the `--dangerously-bypass-hook-trust` flag is
never passed by the engine.

A trusted hash already sitting at the slot this adapter writes is not evidence of anything: this
machine still carries one for a hook that was removed from the same index. The engine therefore
records the declaration it asked for at install time and counts only a hash that CHANGED
afterwards as an acceptance (`_remember_trust`).

The hook is registered under the matcher `Bash`: the body judges shell command lines, and
running it on `apply_patch` would hand it a patch envelope to read as a command. `approval_policy`
and `sandbox_mode` are Codex's own settings, written by Codex when a person picks Approvals or a
sandbox: this adapter never writes them.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tomllib
from pathlib import Path
from typing import Any

from nexgen_core.paths import codex_home
from nexgen_core.runtimes.base import GUARDRAIL_SIDECAR_NAME, GuardrailError, Runtime
from nexgen_core.save_reminders import (
    REMINDER_SOURCES,
    SCRIPT_NAME,
    ReminderSettings,
    append_handler,
    drop_handlers,
    handler_registered,
)

_ADAPTER_NAME = "codex-guardrail-adapter.mjs"
#: The event we register in hooks.json, and the label Codex uses for it in `[hooks.state]`.
_HOOKS_EVENT = "PreToolUse"
_HOOK_STATE_EVENT = "pre_tool_use"
#: The one tool whose calls the guardrail body can read: Codex reports shell commands as `Bash`.
_GUARDRAIL_MATCHER = "Bash"
#: The body gets 5 s; the hook gets 10, so the adapter answers (and says why) before Codex gives up
#: and lets the tool run.
_BODY_TIMEOUT_SECONDS = 5
_HOOK_TIMEOUT_SECONDS = 10

#: The save reminders' events in hooks.json, and the argument the script takes for each.
_REMINDER_EVENTS = {"PreCompact": "precompact", "Stop": "stop"}
#: What Codex calls those events in `[hooks.state]`, where it keeps the person's consent.
_REMINDER_STATE_EVENTS = {"PreCompact": "pre_compact", "Stop": "stop"}

#: What `guardrail_trust` can answer, once the hook is registered.
TRUSTED = "trusted"
UNTRUSTED = "untrusted"
STALE = "stale"


def _hooks_path(home: Path) -> Path:
    """Codex's user-level hook file, the one place this adapter writes its registration."""
    return codex_home(home) / "hooks.json"


def _trust_record_path(home: Path, name: str = "codex-trust.json") -> Path:
    """Where the engine remembers which declaration it asked Codex to accept (machine state)."""
    from nexgen_core.paths import resolve_state_dir

    return resolve_state_dir(home) / "guardrail" / name


def _read_object(path: Path) -> dict:
    """The JSON object at `path`, or {} when it is absent or unusable. Read-only callers only."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an unreadable record only means the engine has no baseline, which the doctor reports as not trusted; it must not raise inside a read"
        return {}
    return data if isinstance(data, dict) else {}


def _load_hooks(path: Path) -> dict:
    """The hook file as a dict, empty when absent, with `hooks` and `PreToolUse` present.

    Raises GuardrailError when the file exists but a half-write would break it: invalid JSON, a
    root that is not an object, or a `hooks`/`PreToolUse` shape this adapter does not own. A key
    that is `null` is read as absent, which is what it means here.
    """
    if not path.is_file():
        return {"hooks": {_HOOKS_EVENT: []}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GuardrailError(f"codex: {path} is not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise GuardrailError(f"codex: the root of {path} is not an object")
    hooks = data.get("hooks")
    if hooks is None:
        data["hooks"] = hooks = {}
    if not isinstance(hooks, dict):
        raise GuardrailError(f"codex: {path}: hooks must be an object")
    entries = hooks.get(_HOOKS_EVENT)
    if entries is None:
        hooks[_HOOKS_EVENT] = entries = []
    if not isinstance(entries, list):
        raise GuardrailError(f"codex: {path}: hooks.{_HOOKS_EVENT} must be a list")
    return data


def _register_guardrail_hook(entries: list[Any], command: str) -> str:
    """Put our adapter's handler under PreToolUse, leaving every other hook exactly where it was.

    Returns "added", "updated" or "" when the registration already matches the spec. The hook is
    found by its command, never by its position: hooks.json also holds hand-written hooks and
    Orca's own, and a group index says nothing about who wrote what. Only one group keeps our
    command, because Codex runs every matching hook and a second copy would consult the body
    twice per command.

    A new group goes LAST, and a group already registered stays in its slot. Codex's consent is
    positional: the `[hooks.state]` key is `<hooks.json>:<event>:<group index>:<handler index>`,
    so putting ours first, or moving it, shifts every hook behind it onto a hash that was
    accepted for another hook and asks each of their owners to accept again.
    """
    wanted = {"type": "command", "command": command, "timeout": _HOOK_TIMEOUT_SECONDS}
    kept: list[Any] = []
    our_group: Any = None
    updated = False
    for group in entries:
        hooks = group.get("hooks") if isinstance(group, dict) else None
        ours = (
            [handler for handler in hooks if isinstance(handler, dict) and handler.get("command") == command]
            if isinstance(hooks, list) else []
        )
        if not ours:
            kept.append(group)
            continue
        if our_group is not None:
            # A duplicate of the group we already repaired: drop our handlers, and the group
            # itself when it held nothing else. Another tool's handler in it stays where it is.
            hooks[:] = [handler for handler in hooks if not any(handler is mine for mine in ours)]
            if hooks:
                kept.append(group)
            updated = True
            continue
        our_group = group
        kept.append(group)
        if len(ours) > 1:
            hooks[:] = [handler for handler in hooks if handler is ours[0] or not any(handler is mine for mine in ours[1:])]
            updated = True
        if ours[0] != wanted or group.get("matcher") != _GUARDRAIL_MATCHER:
            ours[0].clear()
            ours[0].update(wanted)
            group["matcher"] = _GUARDRAIL_MATCHER
            updated = True
    if our_group is None:
        entries.append({"matcher": _GUARDRAIL_MATCHER, "hooks": [wanted]})
        return "added"
    entries[:] = kept
    return "updated" if updated else ""


def _our_slot(entries: list[Any], command: str) -> tuple[int, int, dict] | None:
    """The (group, handler) position of our adapter and the group it sits in, or None."""
    for group_index, group in enumerate(entries):
        hooks = group.get("hooks") if isinstance(group, dict) else None
        for handler_index, handler in enumerate(hooks if isinstance(hooks, list) else []):
            if isinstance(handler, dict) and handler.get("command") == command:
                return group_index, handler_index, group
    return None


def _definition_fingerprint(group: dict) -> str:
    """A stable digest of one declaration, so the engine can tell "same hook" from "changed hook"."""
    canonical = json.dumps(group, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _trusted_hash(home: Path, group_index: int, handler_index: int, state_event: str = _HOOK_STATE_EVENT) -> str | None:
    """The hash Codex recorded for the hook at this slot, or None.

    Codex keeps it in `[hooks.state]` of its own config.toml, under the key
    `<hooks.json path>:<event>:<group index>:<handler index>`. Read only: the engine reports what
    Codex decided, it never writes the decision.
    """
    from nexgen_core.paths import codex_config

    path = codex_config(home)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an unreadable Codex config means no recorded trust, which the doctor reports as not trusted rather than guessing; the file itself is Codex's to repair"
        return None
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    state = hooks.get("state") if isinstance(hooks.get("state"), dict) else {}
    for key, entry in state.items():
        # The path in the key is a Windows drive path, so the four fields are split from the right.
        parts = str(key).rsplit(":", 3)
        if len(parts) != 4 or not isinstance(entry, dict):
            continue
        source, event, group, handler = parts
        if (event, group, handler) != (state_event, str(group_index), str(handler_index)):
            continue
        if os.path.normcase(os.path.abspath(source)) != os.path.normcase(os.path.abspath(_hooks_path(home))):
            continue
        trusted = entry.get("trusted_hash")
        return trusted if isinstance(trusted, str) else None
    return None


def guardrail_trust(home: Path) -> str | None:
    """What Codex's own record says about the guardrail hook registered for this home.

    None when the hook is not registered at all (nothing for anybody to accept), TRUSTED when
    Codex accepted the declaration now on disk, UNTRUSTED when it never did, and STALE when the
    hash on disk still belongs to an earlier declaration. The three answers come from comparing
    the hash Codex wrote with the one it had when the engine last wrote a declaration: a hash the
    engine never saw change is not evidence, because a removed hook leaves its hash behind at the
    same index.
    """
    entries = _load_hooks(_hooks_path(home))["hooks"][_HOOKS_EVENT]
    command = _adapter_command(home)
    slot = _our_slot(entries, command)
    if slot is None:
        return None
    group_index, handler_index, group = slot
    trusted = _trusted_hash(home, group_index, handler_index)
    record = _read_object(_trust_record_path(home))
    if trusted is None or not record:
        return UNTRUSTED
    if record.get("slot", group_index) != group_index:
        # Consent is positional. Our group is not where the engine wrote it, so the hash at this
        # slot belongs to whichever hook was here before: reading it as an acceptance of this
        # declaration is the false green this adapter exists to refuse.
        return UNTRUSTED
    if record.get("definition") != _definition_fingerprint(group):
        return STALE
    if trusted != record.get("trustedHash"):
        return TRUSTED
    # The same hash the engine saw when it wrote this declaration. That is a review Codex still
    # asks for -- of a declaration it had accepted before ("stale") or of one nobody ever
    # accepted and whose slot simply kept an older hook's hash ("untrusted").
    return STALE if record.get("carried") else UNTRUSTED


def _reminder_command(home: Path, event: str) -> str:
    return f'node "{codex_home(home) / SCRIPT_NAME}" codex {_REMINDER_EVENTS[event]}'


def _reminder_record_path(home: Path, event: str) -> Path:
    return _trust_record_path(home, f"codex-trust-{_REMINDER_STATE_EVENTS[event]}.json")


def _reminder_accepted(home: Path, event: str, slot: tuple[int, int, dict]) -> bool:
    """Whether Codex will run the reminder at this slot, from its own record of the person's consent.

    No hash at the slot means nobody accepted it. A hash is not enough when the engine saw one there
    before the person could have answered (a removed hook leaves its own behind). A hook registered
    before the engine kept that memory is taken at Codex's word.
    """
    group_index, handler_index, group = slot
    trusted = _trusted_hash(home, group_index, handler_index, _REMINDER_STATE_EVENTS[event])
    if trusted is None:
        return False
    record = _read_object(_reminder_record_path(home, event))
    if not record:
        return True
    return (
        record.get("slot") == group_index
        and record.get("definition") == _definition_fingerprint(group)
        and trusted != record.get("trustedHash")
    )


def _remember_reminder_trust(home: Path, hooks: dict, written: set[str]) -> None:
    """Keep the baseline of each reminder the engine wrote now, or already keeps one for."""
    for event in _REMINDER_EVENTS:
        slot = _our_slot(hooks.get(event) or [], _reminder_command(home, event))
        path = _reminder_record_path(home, event)
        if slot is None or not (event in written or path.is_file()):
            continue
        group_index, handler_index, group = slot
        trusted = _trusted_hash(home, group_index, handler_index, _REMINDER_STATE_EVENTS[event])
        _remember_trust(home, group, trusted, group_index, path)


def _adapter_command(home: Path) -> str:
    """The exact `command` string registered for this adapter; the hook is found by it."""
    return f'node "{codex_home(home) / _ADAPTER_NAME}"'


class CodexRuntime(Runtime):
    name = "codex"

    def is_installed(self, home: Path) -> bool:
        del home
        # config.toml is NOT a valid signal: this same layer's MCP renderer
        # creates it from scratch on every cycle even on a machine where
        # Codex was never installed. Only the binary on the PATH is a
        # footprint that belongs exclusively to the product.
        return bool(shutil.which("codex"))

    def guardrail_sidecar(self, home: Path) -> Path | None:
        return codex_home(home) / GUARDRAIL_SIDECAR_NAME

    def install_save_reminders(self, home: Path, engine_hooks_dir: Path, settings: ReminderSettings) -> str | None:
        """The line before compaction and the end-of-session reminder, appended after every other hook.

        Codex records consent by position, so a new handler goes at the end of its event's list and
        nothing else moves; switched off, only the handlers naming our script are taken back.
        """
        codex_dir = codex_home(home)
        hooks_path = _hooks_path(home)
        files_changed = self.sync_reminder_files(codex_dir, home, engine_hooks_dir, settings, REMINDER_SOURCES)
        if not settings.deployed and not hooks_path.is_file():
            return f"codex: save reminders removed from {codex_dir}" if files_changed else None
        data = _load_hooks(hooks_path)
        hooks = data["hooks"]
        if not hooks[_HOOKS_EVENT]:
            del hooks[_HOOKS_EVENT]  # `_load_hooks` adds an empty list; it is not ours to write
        registered = False
        written: set[str] = set()
        for event in _REMINDER_EVENTS:
            if settings.deployed:
                events = hooks.setdefault(event, [])
                if not isinstance(events, list):
                    raise GuardrailError(f"codex: {hooks_path}: hooks.{event} must be a list")
                if append_handler(events, _reminder_command(home, event)):
                    written.add(event)
                    registered = True
            elif isinstance(hooks.get(event), list) and drop_handlers(hooks[event], (SCRIPT_NAME,)):
                registered = True
                if not hooks[event]:
                    del hooks[event]
        if registered:
            self.backup(hooks_path)
            self.atomic_write(hooks_path, json.dumps(data, indent=2) + "\n")
        if settings.deployed:
            _remember_reminder_trust(home, hooks, written)
        if registered and settings.deployed:
            return (
                f"codex: save reminders registered in {hooks_path}; Codex skips them until you accept them: "
                "run /hooks inside Codex and trust the NeXgen save reminder hooks"
            )
        if registered or (files_changed and not settings.deployed):
            return f"codex: save reminders removed from {hooks_path}"
        return f"codex: save reminder files updated in {codex_dir}" if files_changed else None

    def reminder_dir(self, home: Path) -> Path:
        return codex_home(home)

    def save_reminder_events(self, home: Path) -> tuple[str, ...]:
        """The reminder events Codex's hooks.json really carries (read-only, tolerant of a bad file)."""
        hooks = _read_object(_hooks_path(home)).get("hooks")
        if not isinstance(hooks, dict):
            return ()
        return tuple(event for event in _REMINDER_EVENTS if handler_registered(hooks.get(event), SCRIPT_NAME))

    def untrusted_reminders(self, home: Path) -> tuple[str, ...]:
        """The registered reminder events Codex would skip, because nobody accepted them in `/hooks`."""
        hooks = _read_object(_hooks_path(home)).get("hooks")
        if not isinstance(hooks, dict):
            return ()
        slots = {event: _our_slot(hooks.get(event) or [], _reminder_command(home, event)) for event in _REMINDER_EVENTS}
        return tuple(event for event, slot in slots.items() if slot and not _reminder_accepted(home, event, slot))

    def install_guardrail(self, home: Path, hook_source: Path, engine_hooks_dir: Path) -> str | None:
        if not self._is_safe_hook_filename(hook_source.name):
            raise GuardrailError(f"codex: unsafe guardrail filename {hook_source.name!r}")
        codex_dir = codex_home(home)

        # The body (private policy) and the engine's adapter, which is what turns an "ask" into a
        # refusal and every crash into a deny, because Codex lets a tool run when a hook fails.
        body_dst = codex_dir / "nexgen-guardrail-hooks" / hook_source.name
        body_changed = self.deploy_bytes(body_dst, hook_source.read_bytes())
        adapter_src = engine_hooks_dir / _ADAPTER_NAME
        if not adapter_src.is_file():
            raise GuardrailError(f"codex: missing engine adapter ({adapter_src})")
        adapter_changed = self.deploy_bytes(codex_dir / _ADAPTER_NAME, adapter_src.read_bytes())
        adapter_changed |= self.deploy_guardrail_core(codex_dir, engine_hooks_dir)
        sidecar_changed = self.write_guardrail_sidecar(
            codex_dir / GUARDRAIL_SIDECAR_NAME,
            body=body_dst,
            home=home,
            timeout=_BODY_TIMEOUT_SECONDS,
            strict=True,
        )

        hooks_path = _hooks_path(home)
        data = _load_hooks(hooks_path)
        entries = data["hooks"][_HOOKS_EVENT]
        outcome = _register_guardrail_hook(entries, _adapter_command(home))
        if outcome:
            self.backup(hooks_path)
            self.atomic_write(hooks_path, json.dumps(data, indent=2) + "\n")

        slot = _our_slot(entries, _adapter_command(home))
        if slot is not None:
            group_index, handler_index, group = slot
            _remember_trust(home, group, _trusted_hash(home, group_index, handler_index), group_index)

        if outcome == "added":
            return (
                f"codex: guardrail hook registered in {hooks_path}; Codex skips it until you accept it: "
                "run /hooks inside Codex and trust the NeXgen guardrail hook"
            )
        if outcome == "updated":
            return f"codex: guardrail hook updated in {hooks_path}; open /hooks inside Codex to accept the change"
        if body_changed or adapter_changed or sidecar_changed:
            return f"codex: guardrail body/adapter updated in {codex_dir}"
        return None


def _remember_trust(
    home: Path, group: dict, trusted: str | None, group_index: int, record_path: Path | None = None,
) -> None:
    """Record the declaration the engine is asking Codex to accept, and where it started from.

    Written only when the declaration changes, or when the group sits at another slot than the
    one recorded (another tool added a group in front): consent is positional, so a hash read
    before the shift says nothing about the slot the hook occupies now.

    Refreshing the record on every cycle would adopt the hash of an acceptance as the baseline,
    and the next cycle would count the hook a person had just accepted as unaccepted again --
    the same mistake, in the opposite direction.

    `carried` says whether the hash now on disk is the acceptance of the declaration being
    replaced: that is what tells "Codex wants a fresh review" apart from "nobody ever accepted
    this, and the slot still carries a removed hook's hash".
    """
    from nexgen_core.files import atomic_write_text

    fingerprint = _definition_fingerprint(group)
    path = record_path or _trust_record_path(home)
    previous = _read_object(path)
    rebaseline = previous.get("slot", group_index) != group_index
    if (
        not rebaseline
        and previous.get("definition") == fingerprint
        and previous.get("slot", group_index) == group_index
    ):
        return
    record = {
        "definition": fingerprint,
        "trustedHash": trusted,
        "slot": group_index,
        "carried": (
            not rebaseline
            and bool(previous)
            and trusted is not None
            and trusted != previous.get("trustedHash")
        ),
    }
    atomic_write_text(path, json.dumps(record, indent=2) + "\n")
