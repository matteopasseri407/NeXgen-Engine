"""The Playwright package is pinned once, in the MCP manifest, and cannot drift.

The server is upstream `@playwright/mcp`, attaching to the browser the user already has open through
the Playwright Extension. There is no launcher script and no debug port any more, so the `npx` spec in
`servers.playwright` is the only pin, and the dependency watch reads it from there. Declaring the same
version again in `modules.browser` would be a second copy that could only drift.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import depwatch  # noqa: E402
from nexgen_core.modules import load_catalog  # noqa: E402

ENGINE = Path(__file__).resolve().parents[2]
MCP_DIR = Path(__file__).resolve().parents[1] / "mcp"
MANIFEST = MCP_DIR / "manifest.yaml"
PINNED = "0.0.86"


def _manifest_playwright() -> dict:
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    return manifest["servers"]["playwright"]


def test_the_manifest_runs_the_upstream_server_attached_through_the_extension():
    entry = _manifest_playwright()
    assert entry["command"] == "npx"
    assert entry["args"] == ["-y", f"@playwright/mcp@{PINNED}", "--extension", "--background", "--no-webmcp"]
    assert (entry["transport"], entry["tier"]) == ("stdio", "core")


def test_the_manifest_keeps_no_launcher_and_no_debug_port():
    """The wrapper and the shared-Chrome CDP endpoint are gone: nothing starts a browser of its own."""
    entry = _manifest_playwright()
    text = " ".join([str(entry["command"]), *[str(arg) for arg in entry["args"]]])
    assert "playwright-human-safe" not in text
    assert "9222" not in text
    assert "windows" not in entry


def test_the_extension_token_is_never_declared_where_an_unset_value_would_be_required():
    """`env: {NAME: ${NAME}}` would make the token mandatory for every install that pairs without one."""
    assert "PLAYWRIGHT_MCP_EXTENSION_TOKEN" not in (_manifest_playwright().get("env") or {})


def test_dependency_watch_reads_the_pin_from_the_manifest():
    pins = depwatch._collect_mcp_pins({"playwright": _manifest_playwright()})
    assert pins == [("MCP server 'playwright' (npm @playwright/mcp)", "npm-version", PINNED, "@playwright/mcp")]


def test_the_browser_module_no_longer_declares_a_second_copy_of_the_pin():
    assert load_catalog(ENGINE)["browser"].upstream == ()


def test_dependency_watch_ignores_a_stale_wraps_copy_in_a_manifest_that_still_has_one():
    pins = depwatch._collect_mcp_pins({
        "wrapped": {"command": "node", "args": ["wrapper.mjs"], "wraps": ["@scope/pkg@1.2.3"]},
        "plain": {"command": "node", "args": ["server.mjs"]},
        "npx": {"command": "npx", "args": ["-y", "other@4.5.6"]},
    })
    assert [(label, kind, pin, key) for label, kind, pin, key in pins] == [
        ("MCP server 'npx' (npm other)", "npm-version", "4.5.6", "other"),
    ]
