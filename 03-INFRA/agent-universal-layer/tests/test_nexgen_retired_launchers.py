"""I launcher di un comando tolto non restano per sempre: si riconoscono dall'intestazione del motore.

In 4.0 `council` e `firecrawl-local` non esistono più, ma i loro launcher restano in `~/.local/bin` (`.cmd` su
Windows) e rispondono "invalid choice". `install_shims` rigenera solo i nomi attuali: qui si verifica che tolga
anche i suoi, riconosciuti dal commento che il motore scrive in testa, e che non tocchi mai un file senza quel
commento — nella stessa cartella vivono launcher di altri strumenti e del Vault.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import shims  # noqa: E402

#: La forma canonica sulla piattaforma in cui gira il test.
SUFFIX = ".cmd" if sys.platform == "win32" else ""


def _engine_launcher(bin_dir: Path, name: str) -> Path:
    """A launcher exactly as an older engine wrote one: same template, same header."""
    content = shims._render(
        name, [name], SCRIPTS_DIR / "nexgen_core" / "cli" / "__init__.py",
        sys.platform == "win32", bin_dir.parent / "runtime",
    )
    path = bin_dir / f"{name}{SUFFIX}"
    path.write_text(content, encoding="utf-8")
    return path


def test_install_shims_removes_the_launchers_the_engine_no_longer_generates(tmp_path):
    bin_dir = tmp_path / "bin"
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path)
    retired = [_engine_launcher(bin_dir, name) for name in ("council", "firecrawl-local")]
    somebody_elses = bin_dir / f"nexgen-secrets{SUFFIX}"
    somebody_elses.write_text(
        "#!/usr/bin/env sh\n# NeXgen secrets store - launcher for the vault-side tool.\nexec python3 secrets.py \"$@\"\n",
        encoding="utf-8",
    )

    changed: list[str] = []
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path, changed=changed)

    assert not any(path.exists() for path in retired), "un launcher che il motore non genera più è rimasto"
    assert somebody_elses.is_file(), "un file senza l'intestazione del motore non si tocca"
    assert sorted(changed) == sorted(str(path) for path in retired)
    for name in [shims.PRIMARY, *shims.LEGACY_ALIASES]:
        assert (bin_dir / f"{name}{SUFFIX}").is_file(), f"il launcher attuale {name} è sparito"


def test_a_launcher_whose_header_cannot_be_read_is_left_where_it_is(tmp_path):
    """Illeggibile non è 'del motore': senza l'intestazione sotto gli occhi, il file resta."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    unreadable = bin_dir / f"council{SUFFIX}"
    unreadable.write_bytes(b"\xff\xfe\x00N\x00e\x00X\x00g\x00e\x00n\x00")

    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path)

    assert unreadable.is_file()


def test_the_agent_chrome_launcher_of_an_older_engine_is_removed(tmp_path):
    """A home that still has the shim the CDP browser tool wrote loses it on the next sync."""
    bin_dir = tmp_path / "bin"
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path)
    old_shim = bin_dir / f"agent-chrome{SUFFIX}"
    old_shim.write_text(
        shims._render("agent-chrome", ["tool", "chrome"], SCRIPTS_DIR / "nexgen_core" / "cli" / "__init__.py",
                      sys.platform == "win32", bin_dir.parent / "runtime"),
        encoding="utf-8",
    )
    assert "agent-chrome" not in shims.LEGACY_ALIASES

    changed: list[str] = []
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path, changed=changed)

    assert not old_shim.exists()
    assert changed == [str(old_shim)]


def test_stale_powershell_launchers_are_removed_but_custom_scripts_remain(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    old = bin_dir / f"{shims.PRIMARY}.ps1"
    old.write_text("$Target = '03-INFRA/scripts/old.ps1'\n& $Target @args", encoding="utf-8")
    custom = bin_dir / f"{next(iter(shims.LEGACY_ALIASES))}.ps1"
    custom.write_text("Write-Host custom", encoding="utf-8")
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=tmp_path)
    assert not old.exists()
    assert custom.read_text(encoding="utf-8") == "Write-Host custom"
