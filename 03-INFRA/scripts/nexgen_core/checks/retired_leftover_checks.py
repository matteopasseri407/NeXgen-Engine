"""The doctor's answer about what 4.0 retired and this machine may still carry.

One job: name each leftover the sync could not, or must not, remove by itself, with the one thing to do about it.
A machine with nothing of the kind gets no line.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import yaml

from nexgen_core import notify, retired_claude_plugin, retired_openclaw, retired_shell_hook
from nexgen_core.checks import security_checks
from nexgen_core.deposit_env import read_deposit
from nexgen_core.i18n import t
from nexgen_core.mcp_render import load_json_object
from nexgen_core.paths import mcp_manifest, openclaw_config
from nexgen_core.report import CheckOutcome, Severity

#: The only remote channel the megaphone has, and the names 3.x read for the one it no longer has.
WEBHOOK_NAME = "AGENT_ALERT_WEBHOOK_URL"
TELEGRAM_NAMES = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
#: The grant the 3.x server role installed. Removing it takes root, which the engine never uses by itself.
SUDO_GRANT = Path("/etc/sudoers.d/nexgen-agents")
#: The CDP wrapper 4.0 removed; a manifest may still start it.
OLD_WRAPPER = "playwright-human-safe.mjs"


def register(run, doc) -> None:
    """The one line `doctor_registry` needs for all of them."""
    home, state = doc.home, doc.state_dir
    run("retired.openclaw", lambda: check_openclaw_leftovers(home, state))
    run("alerts.channel", lambda: check_alert_channel(home))
    run("retired.sudo_grant", lambda: check_sudo_grant(state))
    run("retired.claude_plugin", lambda: check_claude_plugin(state))
    run("retired.shell_hook", lambda: check_shell_hooks(home))
    run("retired.playwright_wrapper", lambda: check_playwright_wrapper(doc.vault_data, doc.engine_root))


def check_openclaw_leftovers(home: Path, state_dir: Path) -> CheckOutcome | None:
    """The 3.x plugin and hourly job, on a machine that has OpenClaw."""
    if not retired_openclaw.present(home):
        return None
    folder, config_path = retired_openclaw.plugin_dir(home), openclaw_config(home)
    problems: list[str] = []
    actions: list[str] = []
    state = retired_openclaw.plugin_state(home)
    if state == "foreign":
        problems.append(t("{path} does not say it is the engine's plugin, so it was left in place", path=folder))
        actions.append(t("If you did not put it there, delete {path} and its 'nexgen' lines under plugins in {config}.",
                         path=folder, config=config_path))
    else:
        try:
            named = retired_openclaw.without_plugin(load_json_object(config_path)) is not None
        except ValueError:  # nexgen: allow reason="an unreadable configuration is the finding this check reports"
            problems.append(t("{path} could not be read, so the old plugin was not removed", path=config_path))
            actions.append(t("Remove 'nexgen' from plugins.allow and plugins.entries in {config}, then run 'nexgen sync'.",
                             config=config_path))
        else:
            if named or state == "ours":
                problems.append(t("the old NeXgen plugin is still installed"))
                actions.append(t("Run 'nexgen sync', then restart the OpenClaw gateway."))
    record = retired_openclaw.job_record(state_dir)
    if record.get("job") == "pending":
        problems.append(t("the hourly job {name} could not be removed ({reason})",
                          name=retired_openclaw.JOB_NAME, reason=record.get("reason", "")))
        actions.append(t("Run 'openclaw cron list --all', then 'openclaw cron rm <id>' for the job {name}.",
                         name=retired_openclaw.JOB_NAME))
    if problems:
        return CheckOutcome(
            id="retired.openclaw", severity=Severity.WARN,
            message=t("OpenClaw still carries pieces of an older NeXgen: {items}.", items="; ".join(problems)),
            action=" ".join(actions), shown=True,
        )
    return CheckOutcome(id="retired.openclaw", severity=Severity.OK,
                        message=t("OpenClaw carries nothing from an older NeXgen"))


def check_alert_channel(home: Path) -> CheckOutcome:
    """Can an alert still reach anyone? Names are read, values never."""
    # The deposit is not a place for the webhook: the commands the timers start load only the manifest's names.
    if os.environ.get(WEBHOOK_NAME) or security_checks._machine_gives(WEBHOOK_NAME, home):
        return CheckOutcome(id="alerts.channel", severity=Severity.OK, message=t("Alerts have a webhook to go to"))
    deposit = read_deposit()
    old = [name for name in TELEGRAM_NAMES
           if name in os.environ or name in deposit or security_checks._machine_gives(name, home)]
    desktop = notify.desktop_is_available()
    action = t("Set {name} to your webhook address as an environment variable of this user "
               "(Linux: a line in ~/.config/environment.d/nexgen.conf; Windows: setx), then sign in again.",
               name=WEBHOOK_NAME)
    if old:
        return CheckOutcome(
            id="alerts.channel", severity=Severity.WARN, shown=True, action=action,
            message=t("{names} still set, but the engine no longer sends to Telegram and there is no webhook.",
                      names=", ".join(old)),
        )
    if not desktop:
        return CheckOutcome(
            id="alerts.channel", severity=Severity.WARN, shown=True, action=action,
            message=t("Alerts from this machine reach nobody: it has no webhook and no desktop."),
        )
    return CheckOutcome(id="alerts.channel", severity=Severity.OK, message=t("Alerts show on this desktop"))


def check_sudo_grant(state_dir: Path, path: Path = SUDO_GRANT,
                     linux: bool = sys.platform.startswith("linux")) -> CheckOutcome | None:
    """Is the 3.x sudo grant still there?"""
    if not linux:
        return None
    try:
        os.stat(path)
    except FileNotFoundError:  # nexgen: allow reason="no grant on this machine is the normal answer"
        return None
    except PermissionError:  # nexgen: allow reason="a closed sudoers folder is judged by the copy the install kept"
        if not (state_dir / "sudoers" / path.name).is_file():
            return None
    return CheckOutcome(
        id="retired.sudo_grant", severity=Severity.WARN, shown=True,
        message=t("An older NeXgen server install left a sudo grant in {path}: some docker, apt, systemctl and "
                  "journalctl commands still run as root without a password.", path=path.as_posix()),
        action=t("Remove it yourself: sudo rm {path}", path=path.as_posix()),
    )


def check_claude_plugin(state_dir: Path) -> CheckOutcome | None:
    """The 3.x Claude Code plugin the sync could not uninstall."""
    if not retired_claude_plugin.installed_by_engine(state_dir):
        return None
    commands = "; ".join(" ".join(("claude", *command)) for command in retired_claude_plugin.COMMANDS)
    return CheckOutcome(
        id="retired.claude_plugin", severity=Severity.WARN, shown=True,
        message=t("Claude Code may still load the old NeXgen plugin, so the guard, servers and skills run twice."),
        action=t("Run 'nexgen sync'. If this line stays, run: {commands}; then delete {path}.",
                 commands=commands, path=retired_claude_plugin.tree(state_dir)),
    )


def check_shell_hooks(home: Path) -> CheckOutcome | None:
    """Startup files that still run the retired notice (a changed block the sync would not touch)."""
    left = [str(path) for path in retired_shell_hook.profiles(home)
            if retired_shell_hook.COMMAND.strip() in (retired_shell_hook.read(path) or "")]
    if not left:
        return None
    return CheckOutcome(
        id="retired.shell_hook", severity=Severity.WARN,
        message=t("Every new shell still starts the engine for the retired update notice: {paths}.",
                  paths=", ".join(left)),
        action=t("Delete the lines that run 'nexgen tool update-notifier' from those files."),
    )


def check_playwright_wrapper(vault_data: Path, engine_root: Path) -> CheckOutcome | None:
    """A server in the person's manifest that still starts the removed wrapper."""
    names = [name for name, entry in _servers(mcp_manifest(vault_data)).items() if OLD_WRAPPER in str(entry)]
    if not names:
        return None
    # The replacement is whatever the engine itself ships, so the pinned version is written in one place.
    shipped = _servers(engine_root / "agent-universal-layer" / "mcp" / "manifest.yaml").get("playwright") or {}
    command = " ".join([str(shipped.get("command", "npx")), *map(str, shipped.get("args") or [])])
    return CheckOutcome(
        id="retired.playwright_wrapper", severity=Severity.WARN, shown=True,
        message=t("The MCP server {names} still starts {wrapper}, which no longer exists.",
                  names=", ".join(map(str, names)), wrapper=OLD_WRAPPER),
        action=t("In {path}, replace its command and args with: {command} (see docs/browser.md), then run 'nexgen sync'.",
                 path=mcp_manifest(vault_data), command=command),
    )


def _servers(manifest: Path) -> dict[Any, Any]:
    """The `servers` table as written; empty when it cannot be read (the manifest check reports that)."""
    try:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):  # nexgen: allow reason="mcp.manifest owns reporting an unreadable manifest"
        return {}
    servers = data.get("servers") if isinstance(data, dict) else None
    return servers if isinstance(servers, dict) else {}
