"""A manifest that still starts the removed CDP wrapper is told what to write instead."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout

#: The engine the doctor runs from: its docs describe the optional private replacement.
ENGINE = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _manifest(vault: Path, servers: str) -> None:
    folder = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    folder.mkdir(parents=True)
    (folder / "manifest.yaml").write_text(f"servers:\n{servers}", encoding="utf-8")


@pytest.mark.parametrize("entry", [
    '    command: node\n    args: ["${ENGINE}/mcp/playwright-human-safe.mjs", "--cdp-endpoint", "x"]\n',
    '    command: npx\n    windows:\n      command: node\n      args: ["C:/x/playwright-human-safe.mjs"]\n',
], ids=["args", "platform-override"])
def test_the_old_wrapper_is_named_with_its_replacement(tmp_path, entry):
    _manifest(tmp_path, f"  playwright:\n{entry}")

    outcome = retired_leftover_checks.check_playwright_wrapper(tmp_path, ENGINE)

    assert outcome.severity == Severity.WARN and outcome.shown
    assert "playwright" in outcome.message
    assert "npx" in outcome.action
    assert "docs/browser.md" in outcome.action
    assert "@playwright/mcp@" not in outcome.action


def test_a_current_manifest_gives_no_line(tmp_path):
    _manifest(tmp_path, '  playwright:\n    command: npx\n    args: ["-y", "@playwright/mcp@0.0.86", "--extension"]\n')

    assert retired_leftover_checks.check_playwright_wrapper(tmp_path, ENGINE) is None


@pytest.mark.parametrize("text", ["", "- a\n- b\n", "servers: [\n"])
def test_a_manifest_it_cannot_read_is_left_to_the_manifest_check(tmp_path, text):
    folder = tmp_path / "03-INFRA" / "agent-universal-layer" / "mcp"
    folder.mkdir(parents=True)
    (folder / "manifest.yaml").write_text(text, encoding="utf-8")

    assert retired_leftover_checks.check_playwright_wrapper(tmp_path, ENGINE) is None
