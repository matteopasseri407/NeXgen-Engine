"""What the Orca installation beside this engine says about their coexistence.

Read-only facts: the CLI and its version, a paired device, an MCP server the manifest
also mounts, an instruction copy past the tightest harness limit, and an old panel.
Plus, on Linux, whether the user unit that runs the Orca server loads the secrets
deposit its bots read: that one is read-only too unless the doctor asks for the fix.
WARN at worst; an absent Orca is a silent OK. Every command has a short timeout
and no exception leaves this module.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from nexgen_core import clean_keep, orca_panel, orca_workspaces, worker_trace
from nexgen_core.checks.instruction_limits_checks import INSTRUCTION_READERS
from nexgen_core.folder_users import Unreadable
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, resolve_engine_root
from nexgen_core.processes import no_window_kwargs
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.save_reminders import read_settings

COMMAND_TIMEOUT_SECONDS = 5  #: a reporting command; anything slower is a hang

#: The drop-in the engine writes so the Orca unit's ExecStartPre can load the deposit.
DEPOSIT_DROPIN = "10-nexgen-deposit.conf"

#: The deposit as it is on disk: `export NAME=value` lines, which `EnvironmentFile=`
#: refuses, so the drop-in strips the `export` into the runtime dir instead.
DEPOSIT_ENV = Path(".config") / "nexgen" / "secrets.env"

#: The IDE CLI prints three parts (`1.4.292`); GNOME Orca, the screen reader some Linux
#: machines ship at `/usr/bin/orca`, prints `Orca 46.1` and must not match.
_VERSION_RE = re.compile(r"^\s*(\d+\.\d+\.\d+)\s*$")


def _run(binary: str, *args: str) -> "subprocess.CompletedProcess[str] | None":
    """One read-only Orca command, or None when it cannot answer."""
    try:
        return subprocess.run([binary, *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=COMMAND_TIMEOUT_SECONDS,
                              stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="a missing or hung CLI is the answer this check reports"
        return None


def _json(binary: str, *args: str) -> dict | None:
    """The `result` object of one `--json` reply, or None when there is none."""
    done = _run(binary, *args)
    if done is None or done.returncode != 0:
        return None
    try:
        data = json.loads(done.stdout or "")
    except ValueError:  # nexgen: allow reason="a reply that is not JSON is reported as no reply"
        return None
    result = data.get("result") if isinstance(data, dict) else None
    return result if isinstance(result, dict) else None


def _binary() -> str | None:
    """The Orca CLI this machine runs: the explicit variable first, then the PATH."""
    if os.environ.get("ORCA_CLI_COMMAND"):
        return os.environ["ORCA_CLI_COMMAND"]
    for name in (("orca-ide", "orca") if sys.platform.startswith("linux") else ("orca",)):
        if shutil.which(name):
            return shutil.which(name)
    return None


def _line(check_id: str, ok: bool, message: str, action: str | None = None) -> CheckOutcome:
    return CheckOutcome(id=check_id, severity=Severity.OK if ok else Severity.WARN,
                        message=message, action=action)


def _paired(binary: str) -> CheckOutcome:
    """Whether at least one device is paired with this machine's Orca."""
    result = _json(binary, "pair", "devices", "--json")
    if result is None:
        return _line("orca.paired", False, t("Orca did not answer 'orca pair devices', so pairing is unknown."),
                     t("Start Orca once, then run 'nexgen doctor' again."))
    devices = result.get("devices")
    count = len(devices) if isinstance(devices, list) else 0
    if count:
        return _line("orca.paired", True, t("Orca has {count} device(s) paired with this machine.", count=count))
    return _line("orca.paired", False, t("No device is paired with Orca on this machine, so the telephone cannot reach it."),
                 t("Run 'orca pair' and connect the device you want to use."))


def _duplicates(binary: str, vault_data: Path) -> CheckOutcome:
    """An MCP server name that both the manifest and Orca mount is a duplicate."""
    result = _json(binary, "mcp", "list", "--json")
    if result is None:
        return _line("orca.mcp_duplicates", False, t("Orca did not answer 'orca mcp list', so duplicates are unknown."),
                     t("Start Orca once, then run 'nexgen doctor' again."))
    servers = result.get("servers")
    names = {str(i.get("name") or i.get("id")) for i in (servers if isinstance(servers, list) else [])
             if isinstance(i, dict) and (i.get("name") or i.get("id"))}
    declared: set[str] = set()
    manifest = mcp_manifest(vault_data)
    if manifest.is_file():
        from nexgen_core.config import load_mcp_manifest

        try:
            declared = set(load_mcp_manifest(manifest).get("servers", {}))
        except Exception:  # nexgen: allow reason="the manifest check reports the error; this line only compares names"
            pass
    duplicates = sorted(names & declared)
    if duplicates:
        return _line("orca.mcp_duplicates", False,
                     t("Orca also mounts MCP server(s) the manifest declares: {names}.", names=", ".join(duplicates)),
                     t("Keep each server in one place: remove it from Orca or from the manifest."))
    return _line("orca.mcp_duplicates", True, t("Orca mounts no MCP server the manifest also declares."))


def _instruction_copies(home: Path) -> list[CheckOutcome]:
    """Every assembled AGENTS.md Orca keeps, measured against the tightest reader limit."""
    limit = min(reader.limit_bytes for reader in INSTRUCTION_READERS)
    roots = [home / ".orca"]
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "orca")
    elif not sys.platform.startswith("win32"):
        roots.append(Path(os.environ["XDG_CONFIG_HOME"]) / "orca" if os.environ.get("XDG_CONFIG_HOME")
                     else home / ".config" / "orca")
    copies = [p for root in roots for p in sorted((root / "acp-instructions-folders").glob("*/AGENTS.md"))]
    if not copies:
        return [_line("orca.instructions", True, t("Orca keeps no assembled instruction copy on this machine."))]
    over = []
    for path in copies:
        try:
            size = path.stat().st_size
        except OSError:  # nexgen: allow reason="a copy that vanished between listing and measuring is not a finding"
            continue
        if size > limit:
            over.append(f"{path.parent.name} ({size}/{limit} bytes)")
    if not over:
        return [_line("orca.instructions", True,
                      t("Every Orca instruction copy fits the tightest harness limit ({limit} bytes).", limit=limit))]
    return [_line("orca.instructions", False,
                  t("An Orca instruction copy is past the tightest harness limit ({limit} bytes): {copies}. "
                    "The harness drops the end of it without saying so.", limit=limit, copies=", ".join(over)),
                  t("Start a new Orca session so the copy is rebuilt, or move task-specific content out of the canonical file."))]


def _linux() -> bool:
    """Whether this is the platform whose user units this check reads."""
    return sys.platform.startswith("linux")


def _units_serving_orca(unit_dir: Path) -> list[Path]:
    """The user units whose `ExecStart` runs the Orca server (`orca`/`orca-ide` + `serve`)."""
    found: list[Path] = []
    for unit in sorted(unit_dir.glob("*.service")):
        try:
            text = unit.read_text(encoding="utf-8", errors="replace")
        except OSError:  # nexgen: allow reason="a unit that cannot be read is not evidence of a missing drop-in"
            continue
        for line in text.splitlines():
            if not line.strip().startswith("ExecStart"):
                continue
            words = line.split("=", 1)[-1].replace('"', " ").split()
            names = {Path(word).name for word in words}
            if names & {"orca", "orca-ide"} and "serve" in names:
                found.append(unit)
                break
    return found


def _deposit_dropin(home: Path, names: set[str]) -> str:
    """The unit fragment: only the declared names, without `export`, in tmpfs.

    One `sed` expression per name the manifest declares, so a provider key the deposit
    also holds (`ANTHROPIC_API_KEY`) is never selected. `%t` is the user manager's
    runtime dir, so no persistent copy of the secrets is made, and
    `EnvironmentFile=-` keeps a missing copy from stopping the unit. No backslash:
    systemd warns about unknown escapes.
    """
    deposit = home / DEPOSIT_ENV
    programs = "; ".join(
        f"/^export[[:space:]]+{name}=/s/^export[[:space:]]+//p" for name in sorted(names)
    )
    return (
        "[Service]\n"
        f'ExecStartPre=/bin/sh -c \'umask 077; sed -nE "{programs}" {deposit} > %t/nexgen-secrets.env\'\n'
        "EnvironmentFile=-%t/nexgen-secrets.env\n"
    )


def check_orca_secrets_deposit(home: Path, vault_data: Path, *, fix: bool = False) -> CheckOutcome:
    """Does the user unit that runs the Orca server load the secrets deposit?

    Claude reads `${VAULT_LIBRARY_TOKEN}` from its environment, so a unit that
    never loads `~/.config/nexgen/secrets.env` leaves every bot it starts without
    the token, and the Vault answers 401. The drop-in cannot pass the whole file
    either: the deposit also holds provider keys, and `ANTHROPIC_API_KEY` in the
    environment switched Claude from its subscription to the paid API. So the list
    comes from the manifest's declared names, and the drop-in is stale the moment
    that list changes. The engine writes it under `--fix` and never restarts the
    service: a person does that, because a restart cuts the sessions running on it.
    """
    from nexgen_core.deposit_env import rendered_env_names

    if not _linux():
        return _line("orca.secrets_deposit", True,
                     t("The Orca server's secrets deposit is checked on Linux/systemd only."))
    unit_dir = home / ".config" / "systemd" / "user"
    units = _units_serving_orca(unit_dir)
    if not units:
        return _line("orca.secrets_deposit", True, t("No user unit runs the Orca server here."))
    if not (home / DEPOSIT_ENV).is_file():
        return _line("orca.secrets_deposit", True,
                     t("No secrets deposit exists here, so the Orca server has nothing to load."))
    names = rendered_env_names(vault_data)
    if not names:
        return _line("orca.secrets_deposit", True,
                     t("No active MCP server declares an environment name, so the deposit has nothing to pass."))
    expected = _deposit_dropin(home, names)
    stale = []
    for unit in units:
        dropin = unit.parent / f"{unit.name}.d" / DEPOSIT_DROPIN
        try:
            current = dropin.read_text(encoding="utf-8")
        except OSError:  # nexgen: allow reason="a drop-in that is absent or unreadable is exactly what this check reports"
            current = None
        if current != expected:
            stale.append(unit)
    if not stale:
        return _line("orca.secrets_deposit", True, t("The Orca server unit loads the secrets deposit."))
    unit_names = ", ".join(unit.name for unit in stale)
    restart = t("restart the service yourself: systemctl --user daemon-reload and "
                "systemctl --user restart {units}", units=unit_names)
    if fix:
        from nexgen_core.files import write_text_if_changed

        for unit in stale:
            dropin = unit.parent / f"{unit.name}.d" / DEPOSIT_DROPIN
            dropin.parent.mkdir(parents=True, exist_ok=True)
            write_text_if_changed(dropin, expected)
        return _line("orca.secrets_deposit", False,
                     t("The secrets deposit drop-in is written for {units}; {restart}.", units=unit_names, restart=restart),
                     t("Run 'systemctl --user daemon-reload' and restart the Orca service yourself."))
    return CheckOutcome(
        id="orca.secrets_deposit",
        severity=Severity.WARN,
        message=t("The Orca server unit does not load the secrets deposit, or its drop-in is out of date, so the "
                  "bots it starts answer 401 from the Vault ({units}).", units=unit_names),
        action=t("Run 'nexgen doctor --fix' to write the drop-in, then {restart}.", restart=restart),
    )


def _panel(binary: str) -> list[CheckOutcome]:
    """Whether Orca runs an older panel than the engine ships; nothing to say where the panel is not installed."""
    panel = orca_panel.shipped(resolve_engine_root().parent / orca_panel.PLUGIN_DIRNAME)
    result = _json(binary, "plugin", "list", "--json") if panel else None
    plugins = result.get("plugins") if result else None
    if panel is None or not isinstance(plugins, list):
        return []
    found = orca_panel.installed(plugins, panel)
    if not found.present:
        return []
    if not found.older:
        return [_line("orca.panel", True, t("Orca runs the panel this engine ships."))]
    return [_line("orca.panel", False,
                  t("Orca runs panel {installed}, this engine ships {shipped}.",
                    installed=found.older, shipped=panel.version),
                  t("Run it yourself, Orca may ask you to approve it: {command}", command=panel.command))]


#: Orca's automatic cleanup rules NeXgen wants on, and their keys in its reply. `inactive` stays the person's choice.
CLEANUP_RULES = {"bot-workspaces": "botWorkspaces", "merged": "merged", "unchanged": "unchanged",
                 "orchestration-workers": "orchestrationWorkers", "automation-runs": "automationRuns"}


def cleanup_rules_off(binary: str) -> list[str] | None:
    """The wanted cleanup rules that are off here, or None when this Orca cannot say."""
    result = _json(binary, "workspace", "cleanup", "rules", "--json")
    rules = {name: result.get(key) for name, key in CLEANUP_RULES.items()} if result else {}
    if not rules or not all(isinstance(rule, dict) for rule in rules.values()):
        return None
    return [name for name, rule in rules.items() if rule.get("enabled") is not True]


def _cleanup(binary: str) -> CheckOutcome:
    """Whether Orca removes finished workspaces by itself."""
    off = cleanup_rules_off(binary)
    if off is None:
        return _line("orca.cleanup", False, t("Orca did not say which automatic cleanup rules are on."),
                     t("Update Orca or start it once, then run 'nexgen doctor' again."))
    if not off:
        return _line("orca.cleanup", True, t("Orca removes finished workspaces by itself."))
    return _line("orca.cleanup", False, t("Orca's automatic cleanup is off for: {rules}.", rules=", ".join(off)),
                 t("Run 'nexgen orca plan' and turn each one on after a yes."))


def _keep_list(binary: str) -> list[CheckOutcome]:
    """The workspaces the keep list names and Orca does not pin: the list protects programs, not them."""
    try:
        keep = clean_keep.load()
        rows = orca_workspaces.workspaces(binary) if keep else []
    except (OSError, orca_workspaces.OrcaSilent):  # nexgen: allow reason="both are reported by the lines that read them"
        return []
    named = [str(row.get("displayName") or row["path"]) for row in rows
             if row.get("path") and not (row.get("isPinned") or row.get("isMainWorktree") or row.get("botHome"))
             and clean_keep.covers(keep, str(row["path"]))]
    if not named:
        return []
    return [_line("orca.keep_list", False,
                  t("The keep list no longer protects workspaces from removal: {names}.", names=", ".join(named[:5])),
                  t("Pin them in Orca; the list still protects programs."))]


def _workers(settings_on: bool) -> list[CheckOutcome]:
    """Silent when what Orca's workers create goes with them."""
    if not settings_on:
        return [_line("orca.worker_traces", False,
                      t("Save reminders are off, so what Orca workers create is not removed."),
                      t("Turn `save_reminders` back on in the permission manifest."))]
    try:
        left = worker_trace.stale()
    except (OSError, Unreadable):  # nexgen: allow reason="a system that cannot list processes is reported by the program checks"
        return []
    if not left:
        return []
    return [_line("orca.worker_traces", False,
                  t("Folders of finished workers are still there: {names}.", names=", ".join(left[:3])),
                  t("The next Orca worker removes them; see worker-trace.log if they stay."))]


def check_orca(home: Path, vault_data: Path) -> list[CheckOutcome]:
    """The facts about Orca, or one silent OK when Orca is not installed at all."""
    binary = _binary()
    done = _run(binary, "--version") if binary else None
    match = _VERSION_RE.match(done.stdout or "") if done is not None and done.returncode == 0 else None
    if binary is None or match is None:
        return [_line("orca.cli", True, t("Orca is not installed here, so there is nothing to compare with it."))]
    return [_line("orca.cli", True, t("Orca {version} answers its CLI.", version=match.group(1))),
            _paired(binary), _duplicates(binary, vault_data), _cleanup(binary), *_keep_list(binary),
            *_workers(read_settings(vault_data).enabled),
            *_instruction_copies(home), *_panel(binary)]
