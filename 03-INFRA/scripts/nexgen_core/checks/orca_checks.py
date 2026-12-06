"""What the Orca installation beside this engine says about their coexistence.

Four read-only facts: the CLI and its version, a paired device, an MCP server the
manifest also mounts, and an instruction copy past the tightest harness limit.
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

from nexgen_core.checks.instruction_limits_checks import INSTRUCTION_READERS
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest
from nexgen_core.report import CheckOutcome, Severity

COMMAND_TIMEOUT_SECONDS = 5  #: a reporting command; anything slower is a hang

#: The IDE CLI prints three parts (`1.4.292`); GNOME Orca, the screen reader some Linux
#: machines ship at `/usr/bin/orca`, prints `Orca 46.1` and must not match.
_VERSION_RE = re.compile(r"^\s*(\d+\.\d+\.\d+)\s*$")


def _run(binary: str, *args: str) -> "subprocess.CompletedProcess[str] | None":
    """One read-only Orca command, or None when it cannot answer."""
    try:
        return subprocess.run([binary, *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=COMMAND_TIMEOUT_SECONDS,
                              stdin=subprocess.DEVNULL, check=False)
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


def check_orca(home: Path, vault_data: Path) -> list[CheckOutcome]:
    """The four facts, or one silent OK when Orca is not installed at all."""
    binary = _binary()
    done = _run(binary, "--version") if binary else None
    match = _VERSION_RE.match(done.stdout or "") if done is not None and done.returncode == 0 else None
    if binary is None or match is None:
        return [_line("orca.cli", True, t("Orca is not installed here, so there is nothing to compare with it."))]
    return [_line("orca.cli", True, t("Orca {version} answers its CLI.", version=match.group(1))),
            _paired(binary), _duplicates(binary, vault_data), *_instruction_copies(home)]
