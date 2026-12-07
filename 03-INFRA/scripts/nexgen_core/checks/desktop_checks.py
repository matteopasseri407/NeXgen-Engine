"""Checks for the desktop apps that share a config with a CLI.

ChatGPT desktop bundles its own Codex and reads the same ~/.codex as the
`codex` CLI, so the two can drift apart without anybody noticing. The check
is read-only: a skew is reported, never "fixed", because which of the two
versions should win is the user's call.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.platforms import existing_roots, installed_desktop_apps
from nexgen_core.processes import no_window_kwargs
from nexgen_core.report import CheckOutcome, Severity

#: How long a version probe may take. The bundled binary is large, but
#: `--version` answers in well under a second; anything slower is a hang.
_VERSION_TIMEOUT_S = 20

_VERSION_RE = re.compile(r"codex-cli\s+(\S+)")


def parse_codex_version(output: str) -> str | None:
    """The version out of `codex --version` ("codex-cli 0.159.2"), or None."""
    match = _VERSION_RE.search(output or "")
    return match.group(1) if match else None


def _binary_version(binary: Path | str) -> str | None:
    """Asks a Codex binary for its version, or None when it cannot say.

    The probe runs with a throwaway CODEX_HOME. Codex writes its home on
    start-up, and a doctor must never touch the ~/.codex that the real
    sessions share.
    """
    try:
        with tempfile.TemporaryDirectory(prefix="nexgen-codex-version-") as scratch:
            env = {**os.environ, "CODEX_HOME": scratch}
            done = subprocess.run(
                [str(binary), "--version"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=_VERSION_TIMEOUT_S,
                env=env,
                check=False,
                **no_window_kwargs(),
            )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return parse_codex_version(done.stdout)


def _bundled_codex() -> Path | None:
    """The Codex binary inside an installed ChatGPT desktop app, if there is one."""
    for app in installed_desktop_apps():
        if not app.bundled:
            continue
        for root in existing_roots(app):
            for relative in app.bundled:
                candidate = root / relative
                if candidate.is_file():
                    return candidate
    return None


def _cli_codex() -> str | None:
    return shutil.which("codex")


def check_codex_desktop_skew() -> CheckOutcome | None:
    """ChatGPT desktop's bundled Codex and the CLI `codex` should be the same version.

    Silent when there is nothing to compare: no desktop app, or no CLI on
    the PATH. UNDETERMINED when a version cannot be read, because a guess
    would look like a verified match or a verified skew.
    """
    bundled = _bundled_codex()
    cli = _cli_codex()
    if bundled is None or cli is None:
        return None

    bundled_version = _binary_version(bundled)
    cli_version = _binary_version(cli)
    if bundled_version is None or cli_version is None:
        unreadable = []
        if bundled_version is None:
            unreadable.append(t("the one bundled in ChatGPT desktop"))
        if cli_version is None:
            unreadable.append(t("the codex CLI"))
        return CheckOutcome(
            id="desktop.codex_version_skew",
            severity=Severity.UNDETERMINED,
            message=t("Could not read the Codex version of {which}, so the desktop app and the CLI were not compared.",
                      which=" / ".join(unreadable)),
        )
    if bundled_version == cli_version:
        return CheckOutcome(
            id="desktop.codex_version_skew",
            severity=Severity.OK,
            message=t("ChatGPT desktop and the codex CLI run the same Codex version ({version})", version=cli_version),
        )
    return CheckOutcome(
        id="desktop.codex_version_skew",
        severity=Severity.WARN,
        message=t(
            "ChatGPT desktop bundles Codex {desktop} but the codex CLI is {cli}; both read the same ~/.codex, "
            "so each may run settings the other does not understand.",
            desktop=bundled_version, cli=cli_version,
        ),
    )


EXTENSION_TOKEN = "PLAYWRIGHT_MCP_EXTENSION_TOKEN"


def _has_screen() -> bool:
    """Whether this machine has a desktop a browser can open on: any Windows or Mac, a Linux with a display."""
    return sys.platform in ("win32", "darwin") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _no_screen_for_the_extension(server: dict, home: Path | None) -> CheckOutcome | None:
    """A machine without a screen left on the extension has a browser that cannot work: name the command."""
    from nexgen_core.mcp_state import apply_state_overrides

    if apply_state_overrides({"playwright": server}, home=home)["playwright"].get("enabled") is False:
        return None
    return CheckOutcome(
        id="desktop.browser_extension",
        severity=Severity.WARN,
        message=t("The browser is set to your own Chrome through the Playwright Extension, and this computer has no screen."),
        action=t("Run 'nexgen browser mode headless' (or 'nexgen browser mode off')."),
    )


def check_browser_extension_token(vault_data: Path, home: Path | None = None) -> CheckOutcome | None:
    """Tells a machine with a screen what to do once for the browser, when the optional token is not set.

    The Playwright server attaches to the person's own Chrome through the "Playwright Extension" and asks
    for approval on the first connection. The token only saves approving every time, so its absence is a
    reminder, never a failure. Only the name is looked up, never the value. A server without a screen has
    no Chrome to attach to, so there it names the command that changes the browser mode. Nothing is said when
    the server is switched off or this machine runs another mode.
    """
    from nexgen_core import browser_mode
    from nexgen_core.checks.security_checks import _token_present
    from nexgen_core.config import load_mcp_manifest

    if browser_mode.mode(home) != "extension":
        return None
    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    try:
        server = load_mcp_manifest(manifest).get("servers", {}).get("playwright")
    except Exception:  # noqa: BLE001  # nexgen: allow reason="mcp.manifest_valid owns reporting a broken manifest; a reminder has nothing to add"
        return None
    if not isinstance(server, dict) or server.get("enabled") is False:
        return None
    if not _has_screen():
        return _no_screen_for_the_extension(server, home) if browser_mode.runs_extension(server) else None
    if _token_present(server, EXTENSION_TOKEN, home):
        return None
    return CheckOutcome(
        id="desktop.browser_extension",
        severity=Severity.WARN,
        message=t("The browser attaches to your own Chrome through the Playwright Extension, and no token for it is set."),
        action=t(
            "Once per computer: install the \"Playwright Extension\" in Chrome, and approve the connection the first "
            "time the agent opens the browser. The token ({name}) is optional: it only saves approving every time.",
            name=EXTENSION_TOKEN,
        ),
    )
