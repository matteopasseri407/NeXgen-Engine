"""The install and maintenance pages name only commands and files the engine has today.

`test_nexgen_docs_commands.py` reads the pages under `docs/`; these are the ones outside it that a person or a bot
follows: the autonomous installer, the entry page, the server deploy guide and the grooming playbook.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parents[2]
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from test_nexgen_docs_commands import _check  # noqa: E402 - the parser walker is owned by that test

PAGES = [
    REPO / "AI-INSTALLER.md",
    REPO / "INIT.md",
    REPO / "README.md",
    REPO / "README.it.md",
    REPO / "00-START-HERE.md",
    REPO / "03-INFRA" / "deploy" / "README.md",
    REPO / "03-INFRA" / "vault-grooming-playbook.md",
    REPO / "03-INFRA" / "agent-universal-layer" / "instructions" / "LOCAL-WORKER.md",
    REPO / "03-INFRA" / "agent-universal-layer" / "instructions" / "AGENTS.md",
]
_INLINE = re.compile(r"`(nexgen [a-z][^`]*)`")
_FENCED = re.compile(r"^\s*(?:\$\s*)?(nexgen [a-z].*)$", re.MULTILINE)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_nexgen_command_the_page_shows_exists(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    shown = set(_INLINE.findall(text)) | set(_FENCED.findall(text))
    wrong = [f"{c}  ->  {why}" for c in sorted(shown) if (why := _check(re.split(r"\s+#\s", c)[0].strip()))]
    assert not wrong, f"{page.name}:\n  " + "\n  ".join(wrong)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_repository_path_the_page_cites_exists(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    missing = [
        path for path in set(re.findall(r"`((?:03-INFRA|docs)/[A-Za-z0-9_./-]+\.(?:md|py|sh|json|yaml))`", text))
        if not (REPO / path).exists()
    ]
    assert not missing, f"{page.name} cites files that are not there: {sorted(missing)}"


def test_the_playbook_names_the_real_command_and_keeps_what_the_runner_reads() -> None:
    text = (REPO / "03-INFRA" / "vault-grooming-playbook.md").read_text(encoding="utf-8")
    assert "vault-groom.sh" not in text and "vault-groom.ps1" not in text
    assert "nexgen vault groom" in text
    assert re.search(r"^archive_root: \S+$", text, re.MULTILINE)
    for step in range(1, 7):
        assert re.search(rf"^{step}\. \*\*", text, re.MULTILINE), step


def test_start_pages_cover_linux_prerequisites_path_and_headless_orca() -> None:
    for path in (REPO / "README.md", REPO / "README.it.md", REPO / "docs" / "first-start.md",
                 REPO / "docs" / "it" / "first-start.md"):
        text = path.read_text(encoding="utf-8").lower()
        assert "python 3.11" in text and "python3-venv" in text
        assert "~/.local/bin" in text and "path" in text
        assert "npx" in text and ("optional" in text or "facoltativi" in text)
        assert "orca-ide serve" in text


def test_readme_does_not_present_yes_as_a_global_option() -> None:
    for path in (REPO / "README.md", REPO / "README.it.md"):
        text = path.read_text(encoding="utf-8").lower()
        assert "not a general option" in text or "non è un'opzione generale" in text
        assert "nexgen vault quarantine --delete" in text
