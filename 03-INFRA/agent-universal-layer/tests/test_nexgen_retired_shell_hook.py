"""The update notice 3.x added to shell startup files leaves them; not one other byte of them changes.

The blocks below are literal copies of what 3.4.0 appended.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n, retired_leftovers  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout

BASH = (b"# NeXgen Engine update notice (managed: `nexgen tool update-notifier --install-shell-hook --remove` to stop).\n"
        b"if [[ $- == *i* ]] && command -v nexgen >/dev/null 2>&1; then\n"
        b"  nexgen tool update-notifier --shell-check\n"
        b"fi\n")
FISH = (b"# NeXgen Engine update notice (managed: `nexgen tool update-notifier --install-shell-hook --remove` to stop).\n"
        b"if status is-interactive; and command -v nexgen >/dev/null 2>&1\n"
        b"  nexgen tool update-notifier --shell-check\n"
        b"end\n")
POWERSHELL = (b"\n# NeXgen Engine update notice (managed: remove this block to stop).\n"
              b"if ($Host.Name -eq 'ConsoleHost' -and (Get-Command nexgen -ErrorAction SilentlyContinue)) {\n"
              b"  nexgen tool update-notifier --shell-check\n"
              b"}\n")
PROFILES = {
    ".bashrc": BASH,
    ".zshrc": BASH,
    ".config/fish/config.fish": FISH,
    ".config/powershell/Microsoft.PowerShell_profile.ps1": POWERSHELL,
}


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _write(home: Path, relative: str, content: bytes) -> Path:
    path = home / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _retire(home: Path) -> list[str]:
    said: list[str] = []
    retired_leftovers.retire(home, home / "state", said.append)
    return said


@pytest.mark.parametrize("relative", sorted(PROFILES))
@pytest.mark.parametrize("eol", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_only_the_block_goes_and_a_copy_is_kept(tmp_path, relative, eol):
    before, after = b"alias ll='ls -l'\n\n", b"export EDITOR=vim  # mine\nlast line without newline"
    original = (before + PROFILES[relative] + after).replace(b"\n", eol)
    path = _write(tmp_path, relative, original)

    said = _retire(tmp_path)

    assert path.read_bytes() == (before + after).replace(b"\n", eol)
    copies = list(path.parent.glob(f"{path.name}.pre-shell-hook-*"))
    assert [copy.read_bytes() for copy in copies] == [original]
    assert any(str(path) in line for line in said)


def test_a_byte_order_mark_survives(tmp_path):
    relative = ".config/powershell/Microsoft.PowerShell_profile.ps1"
    path = _write(tmp_path, relative, b"\xef\xbb\xbf" + POWERSHELL.lstrip(b"\n") + b"Set-Alias g git\n")

    _retire(tmp_path)

    assert path.read_bytes() == b"\xef\xbb\xbfSet-Alias g git\n"


def test_a_block_the_person_edited_is_theirs_and_the_doctor_names_it(tmp_path):
    edited = BASH.replace(b"fi\n", b"  echo ciao\nfi\n")
    path = _write(tmp_path, ".bashrc", edited)

    _retire(tmp_path)

    assert path.read_bytes() == edited
    outcome = retired_leftover_checks.check_shell_hooks(tmp_path)
    assert outcome.severity == Severity.WARN
    assert str(path) in outcome.message


def test_a_profile_without_it_is_not_rewritten(tmp_path):
    path = _write(tmp_path, ".bashrc", b"# mine\n")

    _retire(tmp_path)

    assert list(tmp_path.glob(".bashrc*")) == [path]
    assert retired_leftover_checks.check_shell_hooks(tmp_path) is None
