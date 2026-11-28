"""vault-mcp: il pavimento delle esclusioni non si toglie da una variabile.

Le liste di esclusione sono due: `EXCLUDE_PATH_PREFIXES` per l'indice di
lettura e `WRITE_EXCLUDE_PATH_PREFIXES` per le scritture. Entrambe si
sommano a un pavimento fisso nel codice (`99-SECRETS`, e `.git` per le
scritture): un operatore che scrive la propria lista non deve poter
riaprire la cartella dei segreti o la metadata di git credendo di averla
esclusa. Un `EXCLUDE_PATH_PREFIXES=bozze` che sostituisse il pavimento
avrebbe esattamente quell'effetto, in silenzio.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

VAULT_MCP = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp"
SRC = VAULT_MCP / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server.config import Settings  # noqa: E402
from vault_mcp_server.vault import VaultService  # noqa: E402

#: Every variable these tests touch, so one test's leftovers cannot reach the
#: next: `from_env` reads the real process environment.
EXCLUSION_ENV = ("VAULT_ROOT", "EXCLUDE_PATH_PREFIXES", "WRITE_EXCLUDE_PATH_PREFIXES")


def _settings(tmp_path: Path, **env: str) -> Settings:
    """Settings from a clean environment, with only the given variables set."""
    vault = tmp_path / "vault"
    vault.mkdir(exist_ok=True)
    saved = {key: os.environ.pop(key, None) for key in EXCLUSION_ENV}
    os.environ["VAULT_ROOT"] = str(vault)
    os.environ.update(env)
    try:
        return Settings.from_env()
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _secret_note(settings: Settings) -> Path:
    """A note under 99-SECRETS, written on disk so only the exclusion hides it."""
    note = settings.vault_root / "99-SECRETS" / "keys.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("# Keys\n\nthe password lives here\n", encoding="utf-8")
    return note


def test_a_custom_read_list_does_not_reopen_the_secrets_folder(tmp_path: Path):
    """An operator list is an addition, so 99-SECRETS stays unreadable."""
    settings = _settings(tmp_path, EXCLUDE_PATH_PREFIXES="bozze")
    assert settings.exclude_path_prefixes == ("99-SECRETS", "bozze")
    _secret_note(settings)
    vault = VaultService(settings)

    assert vault._path_allowed("99-SECRETS/keys.md") is False
    with pytest.raises(FileNotFoundError):
        vault.read_note("99-SECRETS/keys.md")
    result = vault.search_notes(query="password", limit=5)
    assert result["total_matches"] == 0
    assert all("99-SECRETS" not in match["path"] for match in result["matches"])


def test_a_custom_write_list_still_blocks_secrets_and_git(tmp_path: Path):
    """The write floor survives the override, so neither folder reopens."""
    settings = _settings(tmp_path, WRITE_EXCLUDE_PATH_PREFIXES="bozze")
    assert settings.write_exclude_path_prefixes == ("99-SECRETS", ".git", "bozze")
    vault = VaultService(settings)

    with pytest.raises(PermissionError, match="99-SECRETS"):
        vault._resolve_write_path("99-SECRETS/leak.md")
    # `.git` is refused twice over: the hidden-segment rule and the floor. The
    # floor is what has to survive an operator list that never names it.
    with pytest.raises((PermissionError, ValueError)):
        vault._resolve_write_path(".git/hooks/pre-commit.md")


def test_an_empty_or_absent_variable_leaves_the_previous_prefixes(tmp_path: Path):
    """Clearing the variable is not a way to widen the server's view either."""
    absent = _settings(tmp_path)
    assert absent.exclude_path_prefixes == ("99-SECRETS",)
    assert absent.write_exclude_path_prefixes == ("99-SECRETS", ".git")

    empty = _settings(tmp_path, EXCLUDE_PATH_PREFIXES="", WRITE_EXCLUDE_PATH_PREFIXES="")
    assert empty.exclude_path_prefixes == ("99-SECRETS",)
    assert empty.write_exclude_path_prefixes == ("99-SECRETS", ".git")


def test_duplicates_and_trailing_slashes_never_produce_double_entries(tmp_path: Path):
    """Two spellings of one prefix are one rule, or the list stops being readable."""
    settings = _settings(
        tmp_path,
        EXCLUDE_PATH_PREFIXES="99-SECRETS/,bozze/,bozze",
        WRITE_EXCLUDE_PATH_PREFIXES="99-SECRETS/, .git/, bozze//",
    )

    for prefixes in (settings.exclude_path_prefixes, settings.write_exclude_path_prefixes):
        keys = [prefix.rstrip("/\\").lower() for prefix in prefixes]
        assert len(keys) == len(set(keys)), prefixes
    assert settings.exclude_path_prefixes[0] == "99-SECRETS"
    assert settings.write_exclude_path_prefixes[:2] == ("99-SECRETS", ".git")
