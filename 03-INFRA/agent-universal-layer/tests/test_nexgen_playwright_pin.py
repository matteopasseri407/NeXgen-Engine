"""Playwright is an optional private server, documented with its setup command."""
from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import depwatch  # noqa: E402
from nexgen_core.modules import load_catalog  # noqa: E402

ENGINE = Path(__file__).resolve().parents[2]
DOC = Path(__file__).resolve().parents[3] / "docs" / "browser.md"
PINNED = "0.0.86"


def test_docs_offer_playwright_as_an_optional_private_server():
    text = DOC.read_text(encoding="utf-8")
    assert "private manifest" in text
    assert "nexgen mcp add playwright" in text
    assert f"@playwright/mcp@{PINNED}" in text
    assert "playwright-human-safe" not in text


def test_the_browser_module_no_longer_declares_a_second_copy_of_the_pin():
    assert load_catalog(ENGINE)["browser"].upstream == ()


def test_dependency_watch_ignores_a_stale_wraps_copy_in_a_private_manifest():
    pins = depwatch._collect_mcp_pins({
        "wrapped": {"command": "node", "args": ["wrapper.mjs"], "wraps": ["@scope/pkg@1.2.3"]},
        "plain": {"command": "node", "args": ["server.mjs"]},
        "npx": {"command": "npx", "args": ["-y", "other@4.5.6"]},
    })
    assert [(label, kind, pin, key) for label, kind, pin, key in pins] == [
        ("MCP server 'npx' (npm other)", "npm-version", "4.5.6", "other"),
    ]
