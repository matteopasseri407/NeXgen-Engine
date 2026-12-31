"""Claude Code adapter: the PreToolUse guardrail hook in ~/.claude/settings.json.

Claude is the only CLI in this package that already natively speaks the
same JSON the guardrail body expects on stdin/stdout, so its adapter translates
nothing. It is there to fail closed: a body registered directly as the hook's command
fails open (see agent-universal-layer/hooks/claude-guardrail-adapter.mjs).

The permission mode (`permissions.defaultMode`) is Claude's own setting, written by
Claude when a person picks it: this adapter never writes it.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from nexgen_core.paths import claude_settings
from nexgen_core.runtimes.base import GUARDRAIL_SIDECAR_NAME, GuardrailError, Runtime
from nexgen_core.save_reminders import (
    BRIEFING_NAME,
    CHECKPOINT_NAME,
    REMINDER_SOURCES,
    SCRIPT_NAME,
    ReminderSettings,
    append_handler,
    drop_handlers,
    handler_registered,
)

_ADAPTER_NAME = "claude-guardrail-adapter.mjs"
#: The body gets 5 s; the hook gets 10, so the adapter answers (and says why) before Claude kills it.
BODY_TIMEOUT_SECONDS = 5
_HOOK_TIMEOUT_SECONDS = 10

#: The tools whose commands the guardrail must see. Claude names a shell call by its tool, and on
#: Windows the shell is the `PowerShell` tool: a `Bash` matcher never matches it, so the hook stayed
#: registered, looked healthy to the doctor, and left every PowerShell command unchecked in the one
#: posture where it is the only brake (https://code.claude.com/docs/en/hooks, Windows tab).
_GUARDRAIL_MATCHER = "Bash|PowerShell"
#: Base policy also classifies MCP tools (server + tool name), so it must see them too.
_GUARDRAIL_MATCHER_WITH_MCP = "Bash|PowerShell|mcp__.*"

#: Matchers that already reach the PowerShell tool: every tool, or both tools by name.
_GUARDRAIL_MATCHERS_COVERING = (None, "", "*", _GUARDRAIL_MATCHER, _GUARDRAIL_MATCHER_WITH_MCP)

#: The hook that re-grounds a reloaded or compacted session in the vault. The save-reminder step
#: deploys it with its briefing text and registers it on `SessionStart`, so its registration in
#: Claude's own settings is the observable fact that Claude receives a briefing.
CHECKPOINT_HOOK_NAME = CHECKPOINT_NAME

#: The events the save reminders use: the briefing, the instructions for a summary and its mark, and the end of a turn.
_REMINDER_EVENTS = ("SessionStart", "PreCompact", "Stop")


def adapter_name() -> str:
    """The file name of the fail-closed adapter, as every Claude surface names it."""
    return _ADAPTER_NAME


def _register_guardrail_hook(entries: list[Any], command: str, legacy_command: str, *, matcher: str = _GUARDRAIL_MATCHER, covering: tuple = _GUARDRAIL_MATCHERS_COVERING) -> str:
    """Put the adapter under `PreToolUse`, repairing an older registration in place.

    Returns "added" for a new group, "updated" when an existing handler or matcher was repaired
    (or a duplicate merged away), and "" when the registration already matched the spec. The
    matcher belongs to the spec: a group left at `Bash` by an older engine is repaired instead of
    counted as "already registered" (and never duplicated beside the repaired one). Only one
    group keeps our command: Claude runs every matching handler once per command, so a second
    copy runs the body twice, doubles the audit count and spends the hook budget twice.
    """
    # Match on the full spec, not the command alone: an entry with our command but a stale timeout
    # or matcher would otherwise be kept forever, while a mere quoting difference would duplicate
    # the group and fire the guardrail twice. The timeout is the adapter's, longer than the body's,
    # so the adapter always answers before Claude would cut it off (a timeout lets the command run).
    wanted = {"type": "command", "command": command, "timeout": _HOOK_TIMEOUT_SECONDS}
    kept: list[Any] = []
    kept_ours = False
    updated = False
    for group in entries:
        hooks = group.get("hooks") if isinstance(group, dict) else None
        ours = (
            [h for h in hooks if isinstance(h, dict) and h.get("command") in (command, legacy_command)]
            if isinstance(hooks, list) else []
        )
        if not ours:
            kept.append(group)
            continue
        if kept_ours:
            # A duplicate of the group we already repaired: drop our handlers, and the group
            # itself when it held nothing else. Another tool's handler in it stays where it is.
            group["hooks"] = [h for h in hooks if not any(h is mine for mine in ours)]
            if group["hooks"]:
                kept.append(group)
            updated = True
            continue
        kept_ours = True
        kept.append(group)
        if all(handler == wanted for handler in ours) and group.get("matcher") in covering:
            continue
        for handler in ours:
            handler.clear()
            handler.update(wanted)
        if group.get("matcher") not in covering:
            group["matcher"] = matcher
        updated = True
    if updated:
        entries[:] = kept
        return "updated"
    if kept_ours:
        return ""
    entries.append({"matcher": matcher, "hooks": [wanted]})
    return "added"


def _only_our_hooks(path: Path) -> bool:
    """Whether a settings file holds nothing but the engine's own hooks: one it created, never touched since."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        commands = [str(h.get("command", "")) for groups in data["hooks"].values() for g in groups for h in g["hooks"]]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):  # nexgen: allow reason="any other shape is not a file the engine wrote"
        return False
    ours = (_ADAPTER_NAME, SCRIPT_NAME, CHECKPOINT_NAME)
    return set(data) == {"hooks"} and bool(commands) and all(any(n in c for n in ours) for c in commands)


class ClaudeRuntime(Runtime):
    name = "claude"

    def _settings_path(self, home: Path) -> Path:
        return claude_settings(home)

    def is_installed(self, home: Path) -> bool:
        if shutil.which("claude"):
            return True
        # settings.json is Claude Code's own file, unlike ~/.claude.json (MCP
        # config), which this layer rewrites on every cycle. One holding only
        # our hooks was created by us and says nothing once `claude` is gone.
        path = self._settings_path(home)
        return path.is_file() and not _only_our_hooks(path)

    def _load_settings(self, home: Path) -> dict[str, Any] | None:
        """Empty for an installed Claude that has no file yet, None where there is nothing to merge into. Raises GuardrailError if it exists but is unsafe to
        modify -- invalid JSON, a root that isn't an object, or a `hooks`
        shape that a half-write would break."""
        path = self._settings_path(home)
        if not path.is_file():
            # Claude writes it when a setting first changes: installed and never configured still gets the hooks.
            return {} if shutil.which("claude") and not os.path.lexists(path) else None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            # ValueError covers both malformed JSON and undecodable bytes
            # (UnicodeDecodeError): either way the file is unsafe to modify.
            raise GuardrailError(f"claude: {path} is not valid JSON ({exc})") from exc
        if not isinstance(data, dict):
            raise GuardrailError(f"claude: the root of {path} is not an object")
        hooks = data.get("hooks")
        if hooks is not None:
            if not isinstance(hooks, dict):
                raise GuardrailError(f"claude: {path}: hooks must be an object")
            for event, matchers in hooks.items():
                if not isinstance(matchers, list):
                    raise GuardrailError(f"claude: {path}: hooks.{event} must be a list")
                if any(not isinstance(m, dict) for m in matchers):
                    raise GuardrailError(f"claude: {path}: hooks.{event} contains a non-object entry")
        return data

    def guardrail_sidecar(self, home: Path) -> Path | None:
        return home / ".claude" / GUARDRAIL_SIDECAR_NAME

    def install_guardrail(self, home: Path, hook_source: Path, engine_hooks_dir: Path) -> str | None:
        """The one way this engine registers Claude Code's hook: the classic merge.

        Orca writes its own groups into the same `settings.json` on every agent start and
        treats that as normal, so there is no second mechanism to stand down for.
        """
        return self._install_guardrail_impl(home, hook_source, engine_hooks_dir)

    def _install_guardrail_impl(self, home: Path, hook_source: Path, engine_hooks_dir: Path) -> str | None:
        from nexgen_core.runtimes.base import Runtime

        hook_name = hook_source.name
        if not Runtime._is_safe_hook_filename(hook_name):
            raise GuardrailError(f"claude: unsafe guardrail filename {hook_name!r}")
        data = self._load_settings(home)
        if data is None:
            return None
        claude_dir = home / ".claude"

        # The body (private policy) and the engine's adapter. Claude speaks the body's own
        # JSON, so the adapter translates nothing: it exists to fail CLOSED. A hook registered
        # directly fails open, because Claude treats any exit code but 2, and any timeout,
        # as a non-blocking error and runs the command anyway.
        body_dst = claude_dir / "nexgen-guardrail-hooks" / hook_source.name
        body_changed = self.deploy_guardrail_body(body_dst, hook_source)
        adapter_src = engine_hooks_dir / _ADAPTER_NAME
        if not adapter_src.is_file():
            raise GuardrailError(f"claude: missing engine adapter ({adapter_src})")
        adapter_dst = claude_dir / _ADAPTER_NAME
        adapter_changed = self.deploy_bytes(adapter_dst, adapter_src.read_bytes())
        adapter_changed |= self.deploy_guardrail_core(claude_dir, engine_hooks_dir)
        sidecar_changed = self.write_guardrail_sidecar(
            claude_dir / GUARDRAIL_SIDECAR_NAME, body=body_dst, home=home, timeout=BODY_TIMEOUT_SECONDS,
        )

        command = f'node "{adapter_dst}"'
        # Before the adapter existed the body itself was the hook's command.
        legacy_command = f'node "{claude_dir / hook_source.name}"'
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise GuardrailError("claude: settings.hooks is not an object")
        entries = hooks.setdefault("PreToolUse", [])
        if not isinstance(entries, list):
            raise GuardrailError("claude: settings.hooks.PreToolUse is not a list")
        is_base = hook_source.name == "nexgen-guardrail-base.mjs"
        if is_base:
            matcher = _GUARDRAIL_MATCHER_WITH_MCP
            covering = _GUARDRAIL_MATCHERS_COVERING
        else:
            matcher = _GUARDRAIL_MATCHER
            covering = (None, "", "*", _GUARDRAIL_MATCHER)
        outcome = _register_guardrail_hook(entries, command, legacy_command, matcher=matcher, covering=covering)
        if outcome:
            path = self._settings_path(home)
            self.backup(path)
            self.atomic_write(path, json.dumps(data, indent=2) + "\n")
            if outcome == "added":
                return f"claude: guardrail hook registered in {path}"
            return f"claude: guardrail hook spec updated in {path}"
        if body_changed or adapter_changed or sidecar_changed:
            return f"claude: guardrail body/adapter updated in {claude_dir}"
        return None


    def _reminder_commands(self, claude_dir: Path) -> dict[str, str]:
        script = claude_dir / SCRIPT_NAME
        return {
            "SessionStart": f'node "{claude_dir / CHECKPOINT_NAME}"',
            "PreCompact": f'node "{script}" claude precompact',
            "Stop": f'node "{script}" claude stop',
        }

    def install_save_reminders(self, home: Path, engine_hooks_dir: Path, settings: ReminderSettings) -> str | None:
        """The briefing on `SessionStart`, the mark on `PreCompact` and the reminder on `Stop`; or none of them.

        Each handler is appended to its event's list, so another tool's hooks keep their positions;
        switched off, only the handlers that name our two scripts are taken back.
        """
        data = self._load_settings(home)
        if data is None:
            return None
        claude_dir = home / ".claude"
        files_changed = self.sync_reminder_files(
            claude_dir, home, engine_hooks_dir, settings, (*REMINDER_SOURCES, CHECKPOINT_NAME, BRIEFING_NAME),
        )
        # Older engines also ran the briefing before a summary, where its text never reached the model.
        registered = self._drop_ours(data, "PreCompact", (CHECKPOINT_NAME,))
        # Older engines added a next-prompt bot reminder; this policy drops it from Claude settings.
        registered |= self._drop_ours(data, "UserPromptSubmit")
        for event, command in self._reminder_commands(claude_dir).items():
            if settings.deployed:
                groups = data.setdefault("hooks", {}).setdefault(event, [])
                registered |= append_handler(groups, command)
                continue
            registered |= self._drop_ours(data, event)
        path = self._settings_path(home)
        if registered:
            self.backup(path)
            self.atomic_write(path, json.dumps(data, indent=2) + "\n")
        verb = "registered in" if settings.deployed else "removed from"
        if registered:
            return f"claude: save reminders {verb} {path}"
        if files_changed:
            return f"claude: save reminders {'updated' if settings.deployed else 'removed'} in {claude_dir}"
        return None

    @staticmethod
    def _drop_ours(data: dict[str, Any], event: str, needles: tuple[str, ...] = (SCRIPT_NAME, CHECKPOINT_NAME)) -> bool:
        """Take our handlers out of one event, and the event itself when nothing else was there."""
        groups = (data.get("hooks") or {}).get(event)
        if not isinstance(groups, list) or not drop_handlers(groups, needles):
            return False
        if not groups:
            del data["hooks"][event]
        return True

    def reminder_dir(self, home: Path) -> Path:
        return home / ".claude"

    def save_reminder_events(self, home: Path) -> tuple[str, ...]:
        """The reminder events Claude's own settings really carry (read-only, tolerant of a bad file)."""
        try:
            hooks = json.loads(self._settings_path(home).read_text(encoding="utf-8")).get("hooks")
        except (OSError, ValueError, AttributeError):  # nexgen: allow reason="an unreadable settings file carries no reminders, the same answer as a machine that never had them"
            return ()
        if not isinstance(hooks, dict):
            return ()
        needles = {
            "SessionStart": CHECKPOINT_NAME, "PreCompact": SCRIPT_NAME, "Stop": SCRIPT_NAME,
            "UserPromptSubmit": SCRIPT_NAME,
        }
        return tuple(event for event in _REMINDER_EVENTS if handler_registered(hooks.get(event), needles[event]))


def checkpoint_registered(home: Path) -> bool:
    """Whether Claude Code already runs the vault-briefing hook on `SessionStart`.

    Read-only, and tolerant by design: an unreadable or malformed settings file means "no
    briefing", which is the same answer as a machine where nobody wired the hook. The engine
    never writes this registration; it only reads the fact.
    """
    try:
        data = json.loads(claude_settings(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an unreadable settings file means no briefing, which is the same answer as a machine that never wired the hook"
        return False
    hooks = data.get("hooks") if isinstance(data, dict) else None
    groups = hooks.get("SessionStart") if isinstance(hooks, dict) else None
    if not isinstance(groups, list):
        return False
    for group in groups:
        inner = group.get("hooks") if isinstance(group, dict) else None
        for item in inner if isinstance(inner, list) else []:
            command = item.get("command") if isinstance(item, dict) else None
            if isinstance(command, str) and CHECKPOINT_HOOK_NAME in command:
                return True
    return False
