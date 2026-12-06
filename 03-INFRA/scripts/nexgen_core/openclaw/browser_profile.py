"""The browser OpenClaw drives: one it manages on a server, and none on a desktop.

One job: decide the `browser` section each role needs from the file already in
force, and say the words that justify it. A gateway with no screen drives a
Chromium it started itself, in OpenClaw's own empty profile, because an
always-on browser must never carry a person's logins: the engine finds that
binary and never installs it.

A machine with a screen drives no browser through OpenClaw at all. The engine
used to point it at the shared Chrome it keeps on loopback port 9222, and that
attachment is what this module now retires: OpenClaw's built-in `browser` plugin
held on to the person's own Chrome and took the downloads of their sessions, and
an agent that needs a page reaches it through the `playwright` MCP instead.
Nothing is ever added to a desktop's browser section.

`attachOnly: true` is not a preference. Without it OpenClaw reads a loopback
`cdpUrl` as a profile of its own, tries to manage a browser it did not start and
reports port ownership errors. A loopback profile a person writes by hand still
needs it, which is what `attach_only_missing` tells the doctor. OpenClaw's
validator also refuses any key it does not know, so the sections written here
carry exactly the keys its schema names.

Nothing here writes a file, starts a browser or opens a socket: the paths are
read, and the rest is one decision the plan and the node setup share.
"""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

__all__ = [
    "PROFILE_NAME",
    "SERVER_PROFILE",
    "NodeBrowser",
    "attach_only_missing",
    "host_chrome",
    "is_snap",
    "newest_playwright_chrome",
    "plan_node_browser",
    "playwright_cache",
    "server_section",
]

#: The profile the engine used to add on a node: the one this module retires.
PROFILE_NAME = "nexgen"

#: OpenClaw's own managed profile: empty, and never the person's.
SERVER_PROFILE = "openclaw"

#: The port the engine's shared Chrome holds, and the one a legacy profile named.
LEGACY_CDP_PORT = 9222

#: The cache `npx playwright install chromium` writes into, under the user that ran it.
PLAYWRIGHT_CACHE = (".cache", "ms-playwright")

#: A Chromium a managed launch can use, beside Playwright's own build.
GOOGLE_CHROME = Path("/usr/bin/google-chrome-stable")

#: The snap tree: its AppArmor confinement breaks the launch OpenClaw performs.
SNAP_NAME = "snap"

#: Hosts a `cdpUrl` can name when the browser is on this machine.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _text(value: Any) -> str:
    """A non-empty string, or nothing: a key holding only whitespace decides nothing."""
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _section(document: dict[str, Any], name: str) -> dict[str, Any]:
    """One section of a configuration document, or an empty one when it is absent."""
    value = document.get(name)
    return value if isinstance(value, dict) else {}


def is_snap(path: Path) -> bool:
    """Whether a binary lives in the snap tree, whose confinement breaks a managed launch."""
    return SNAP_NAME in Path(path).parts[:-1]


def playwright_cache(home: Path | None = None) -> Path:
    """Where Playwright installs its browsers for the user that ran the install."""
    return resolve_home(home).joinpath(*PLAYWRIGHT_CACHE)


def _revision(directory: Path) -> int:
    """The revision number at the end of a Playwright directory name, or -1 without one."""
    found = re.search(r"(\d+)$", directory.name)
    return int(found.group(1)) if found else -1


def newest_playwright_chrome(cache_root: Path) -> Path | None:
    """The newest Playwright Chromium under a cache directory, or None.

    The revision in the directory name decides, not the modification time: two
    installs on one host leave both behind, and the one `npx playwright install`
    would start is the newest. `chromium-*` also skips the headless shell, which
    is a different binary and cannot serve a managed launch.
    """
    directories = [entry for entry in cache_root.glob("chromium-*") if entry.is_dir()]
    for directory in sorted(directories, key=_revision, reverse=True):
        for binary in sorted(directory.glob("chrome-linux*/chrome")):
            if binary.is_file() and not is_snap(binary):
                return binary
    return None


def host_chrome(home: Path | None = None) -> str | None:
    """A Chromium on this host that a managed launch can use, or None.

    Playwright's own build comes first: it installs for the service user without
    touching the system packages, and it is the one measured to work where the
    distro's snap package does not. Google's package is the fallback for a host
    that already has Chrome. The apt `chromium-browser` shim is a snap launcher
    and is never a candidate here.
    """
    playwright = newest_playwright_chrome(playwright_cache(home))
    if playwright is not None:
        return str(playwright)
    if GOOGLE_CHROME.is_file() and not is_snap(GOOGLE_CHROME):
        return str(GOOGLE_CHROME)
    return None


def _no_chromium_note() -> str:
    """What a person installs when the gateway has no browser to drive, and what not to use."""
    return t("No Chromium that a managed launch can use was found on this server: as the gateway's user run "
             "'npx playwright@latest install chromium', then as root "
             "'npx playwright@latest install-deps chromium', and run this setup again. Do not use the "
             "'chromium' snap package: its AppArmor confinement breaks the managed launch.")


def server_section(
    document: dict[str, Any], home: Path | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """The `browser` block a gateway with no screen needs, and the note when it cannot have one.

    A path the person already wrote is kept untouched, unless it is a snap
    package: that one is the documented failure, not a choice, so a usable binary
    replaces it and the plan says why. A `defaultProfile` the person set stays
    theirs, and every other key in the section stays as written; OpenClaw's own
    empty profile is proposed only where the file names none.
    """
    browser = _section(document, "browser")
    declared = _text(browser.get("executablePath"))
    if declared and not is_snap(Path(declared)):
        return None, None
    found = host_chrome(home)
    if found is None:
        return None, _no_chromium_note()
    block: dict[str, Any] = {
        **browser,
        "enabled": True,
        "headless": True,
        "noSandbox": True,
        "executablePath": found,
    }
    if not _text(browser.get("defaultProfile")):
        block["defaultProfile"] = SERVER_PROFILE
    note = None
    if declared:
        note = t("The browser path in the file was '{declared}', a snap package whose confinement breaks the "
                 "managed launch: the Chromium at {found} is used instead.", declared=declared, found=found)
    return block, note


@dataclass(frozen=True)
class NodeBrowser:
    """The `browser` section to write on a node, and the lines that explain it."""

    #: The whole section, merged over the keys the person wrote, or None to change nothing.
    section: dict[str, Any] | None = None
    notes: tuple[str, ...] = ()


def _is_legacy_attachment(entry: Any) -> bool:
    """Whether a profile is the engine's own old attachment to the shared Chrome on 9222.

    Any other value under the same name is the person's: a port they chose, or a
    profile they wrote themselves, is never the engine's to take away.
    """
    if not isinstance(entry, dict):
        return False
    url = _text(entry.get("cdpUrl"))
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port
    except ValueError:  # nexgen: allow reason="a cdpUrl the parser cannot read is not the engine's attachment, and a malformed value a person typed must not abort the apply"
        return False
    host = (parsed.hostname or "").strip().lower()
    return (host in LOOPBACK_HOSTS or host.startswith("127.")) and port == LEGACY_CDP_PORT


def _without_legacy_attachment(browser: dict[str, Any]) -> dict[str, Any]:
    """The section with the engine's old attachment taken out, and the person's keys kept.

    `defaultProfile` is cleared only when it named that profile. The section is
    switched off only when nothing is left to drive: another profile, or a path
    the person wrote, still says something about this machine.
    """
    profiles = _section(browser, "profiles")
    remaining = {name: entry for name, entry in profiles.items() if name != PROFILE_NAME}
    section = {key: value for key, value in browser.items() if key != "profiles"}
    if remaining:
        section["profiles"] = remaining
    if _text(browser.get("defaultProfile")) == PROFILE_NAME:
        section.pop("defaultProfile", None)
    if not remaining and not _text(browser.get("executablePath")):
        section["enabled"] = False
    return section


def _retirement_notes(legacy: dict[str, Any], section: dict[str, Any]) -> list[str]:
    """The lines that say what was retired, and what OpenClaw does instead."""
    url = _text(legacy.get("cdpUrl"))
    notes = [
        t("Browser profile '{name}': it attached OpenClaw to the shared Chrome on {url}, and it is removed. "
          "OpenClaw drives no browser of its own here, and an agent that needs a page uses the 'playwright' "
          "MCP.", name=PROFILE_NAME, url=url),
    ]
    if section.get("enabled") is False:
        notes.append(t("browser.enabled: false, so the built-in browser plugin neither attaches to a browser "
                       "on this PC nor takes the downloads of the Chrome the person uses."))
    return notes


def plan_node_browser(document: dict[str, Any]) -> NodeBrowser:
    """The `browser` section a node needs: its own file with the engine's old attachment taken out.

    Nothing is ever added. The engine used to add a `nexgen` profile pointing at
    the shared Chrome on loopback 9222, and that block is retired here, so
    OpenClaw's built-in browser plugin stops attaching to the person's Chrome,
    stops taking the downloads of their own sessions, and an agent that needs a
    page goes through the `playwright` MCP.

    Every other profile the person wrote stays exactly as it is, and the section
    is switched off only where no profile and no custom `executablePath` remain.
    A file that carries none of this is not rewritten, so a second apply changes
    nothing.
    """
    browser = _section(document, "browser")
    declared = _section(browser, "profiles").get(PROFILE_NAME)
    if not _is_legacy_attachment(declared):
        return NodeBrowser(None, ())
    section = _without_legacy_attachment(browser)
    return NodeBrowser(section, tuple(_retirement_notes(declared, section)))


def _is_loopback(url: str) -> bool:
    """Whether a `cdpUrl` names a browser on this machine rather than one elsewhere."""
    host = (urllib.parse.urlparse(url).hostname or "").strip().lower()
    return host in LOOPBACK_HOSTS or host.startswith("127.")


def attach_only_missing(document: dict[str, Any]) -> tuple[str, ...]:
    """The profiles that attach to a loopback port without saying they only attach.

    OpenClaw reads such a profile as one it manages, so it tries to own a browser
    it did not start and reports port ownership errors. The fix is one key.
    """
    profiles = _section(_section(document, "browser"), "profiles")
    missing: list[str] = []
    for name, entry in profiles.items():
        if not isinstance(entry, dict):
            continue
        url = _text(entry.get("cdpUrl"))
        if url and _is_loopback(url) and entry.get("attachOnly") is not True:
            missing.append(str(name))
    return tuple(sorted(missing))
