"""`init --check` answers about the memory with the standard library alone, whatever this computer already has.

Whether the computer already has a server address decides which path runs. Here it has none, neither in
the caller's environment nor where the system keeps it, so a maintainer's computer sees what a clean
machine sees.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import test_nexgen_bootstrap_stdlib_only as clean
from test_nexgen_bootstrap_stdlib_only import REACHED, REPO, _run

URL = "https://memory.example.com/mcp"
LOADED = "import nexgen_core.runtime as runtime"
NOTHING_KEPT = LOADED + """
import nexgen_core.machine_variables as machine_variables
machine_variables.machine_gives = lambda name, home: False"""


@pytest.fixture(autouse=True)
def _a_computer_with_no_address_anywhere(monkeypatch) -> None:
    for name in ("VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    assert clean.WRAPPER.count(LOADED) == 1
    monkeypatch.setattr(clean, "WRAPPER", clean.WRAPPER.replace(LOADED, NOTHING_KEPT))


@pytest.mark.parametrize("args", [
    [],
    ["--memory", "local"],
    ["--memory", "new-server"],
    ["--memory", "server", "--server-url", URL],
    ["--memory", "server", "--server-url", URL, "--for", "company", "--spaces", "staff"],
])
def test_check_says_what_it_would_do_with_no_server_address_around(tmp_path: Path, args: list[str]) -> None:
    done = _run(tmp_path, "--check", "--json", *args, root=REPO)

    output = done.stdout + done.stderr
    assert "Traceback" not in output and "ModuleNotFoundError" not in output, output
    assert done.returncode == 0, output


def test_a_company_install_reaches_the_step_that_creates_the_environment(tmp_path: Path) -> None:
    done = _run(tmp_path, "--yes", "--for", "company", "--memory", "server", "--server-url", URL)

    output = done.stdout + done.stderr
    assert "ModuleNotFoundError" not in output, output
    assert REACHED in output, output
