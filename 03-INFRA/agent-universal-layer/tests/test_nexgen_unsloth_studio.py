"""Unsloth Studio alignment: the local harness's own SQLite database.

Every test builds its own `studio.db` under `tmp_path`: the real
`~/.unsloth/studio/studio.db` is never opened, never written, never backed up.
`shutil.which` is always zeroed so the result of `is_installed` depends on the
logic and not on what happens to be installed on the machine running the tests.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import guard_instructions  # noqa: E402
from nexgen_core import unsloth_studio  # noqa: E402
from nexgen_core.runtimes.unsloth import UnslothRuntime  # noqa: E402

BOOTSTRAP = "# Nexgen Local\n\nRispondi in italiano, in modo diretto.\n"
USER_PRESET = {
    "name": "Gemma 12B accurato",
    "params": {"temperature": 0.7, "topP": 0.95, "systemPrompt": "Rispondi in italiano."},
    "loadConfig": {"maxSeqLength": 131072.0, "nParallel": 1},
}

SCHEMA = (
    """
    CREATE TABLE chat_settings (
        key TEXT NOT NULL PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE mcp_servers (
        id TEXT NOT NULL PRIMARY KEY,
        display_name TEXT NOT NULL,
        url TEXT NOT NULL,
        headers_json TEXT,
        is_enabled INTEGER NOT NULL DEFAULT 1,
        use_oauth INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
)


class Runner:
    """The three attributes the alignment reads, and nothing else."""

    def __init__(self, home: Path, vault_data: Path, engine_root: Path) -> None:
        self.home = home
        self.vault_data = vault_data
        self.engine_root = engine_root


@pytest.fixture(autouse=True)
def _no_ambient_vault(monkeypatch):
    """A test must not register the Vault reader merely because this host exports it."""
    monkeypatch.delenv("VAULT_LIBRARY_URL", raising=False)
    monkeypatch.delenv("VAULT_MCP_TOKEN", raising=False)


def _runner(tmp_path: Path, *, bootstrap_in: str = "vault") -> Runner:
    home = tmp_path / "home"
    vault = tmp_path / "vault"
    engine = tmp_path / "engine"
    for path in (home, engine):
        path.mkdir(parents=True, exist_ok=True)
    if bootstrap_in == "vault":
        target = vault / "03-INFRA" / "agent-universal-layer" / "instructions" / "LOCAL-BOOTSTRAP.md"
    else:
        target = engine / "agent-universal-layer" / "instructions" / "LOCAL-BOOTSTRAP.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(BOOTSTRAP, encoding="utf-8")
    return Runner(home=home, vault_data=vault, engine_root=engine)


def _studio_db(home: Path) -> Path:
    return home / ".unsloth" / "studio" / "studio.db"


def _make_db(home: Path, *, with_chat_settings: bool = True, with_mcp: bool = True) -> Path:
    db = _studio_db(home)
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    try:
        if with_chat_settings:
            con.execute(SCHEMA[0])
            presets = json.dumps([USER_PRESET])
            now = "2026-12-05T14:29:59.775671+00:00"
            for key, value in (
                ("customPresets", presets),
                ("activePreset", json.dumps(USER_PRESET["name"])),
                ("inferenceParamsByModel", '{"model/a": {"temperature": 0.7}}'),
                ("openai_api_auto_switch_overrides", '{"model/a:UD-IQ4_XS": {"n_parallel": 1}}'),
            ):
                con.execute(
                    "INSERT INTO chat_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                    (key, value, now),
                )
        if with_mcp:
            con.execute(SCHEMA[1])
        con.commit()
    finally:
        con.close()
    return db


def _rows(db: Path, query: str, params: tuple = ()) -> list[tuple]:
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        return [tuple(row) for row in con.execute(query, params)]
    finally:
        con.close()


def _setting(db: Path, key: str):
    rows = _rows(db, "SELECT value_json FROM chat_settings WHERE key = ?", (key,))
    return None if not rows else json.loads(rows[0][0])


def test_no_studio_db_is_a_noop_that_creates_nothing(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    before = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))

    actions = unsloth_studio.align_unsloth_studio(runner)

    assert actions == []
    after = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    assert after == before
    assert not (runner.home / ".unsloth").exists()


def test_the_managed_preset_is_created_beside_the_users_own(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    db = _make_db(runner.home)

    actions = unsloth_studio.align_unsloth_studio(runner)

    presets = _setting(db, "customPresets")
    names = [preset["name"] for preset in presets]
    assert names == [USER_PRESET["name"], "Nexgen Local"]
    assert presets[0] == USER_PRESET, "the user's own preset is byte-for-byte the same"
    managed = presets[1]["params"]["systemPrompt"]
    assert managed == BOOTSTRAP
    assert _setting(db, "activePreset") == USER_PRESET["name"]
    assert _setting(db, "inferenceParamsByModel") == {"model/a": {"temperature": 0.7}}
    assert _setting(db, "openai_api_auto_switch_overrides") == {"model/a:UD-IQ4_XS": {"n_parallel": 1}}
    assert actions


def test_a_second_run_changes_nothing_and_registers_lazy_mcp_once(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    db = _make_db(runner.home)
    unsloth_studio.align_unsloth_studio(runner)
    first = _rows(db, "SELECT id, url, headers_json, is_enabled, created_at FROM mcp_servers")
    assert len(first) == 1
    server_id, url, headers, enabled, created_at = first[0]

    actions = unsloth_studio.align_unsloth_studio(runner)

    assert actions == []
    second = _rows(db, "SELECT id, url, headers_json, is_enabled, created_at FROM mcp_servers")
    assert second == first
    assert server_id and created_at
    assert "lazy-mcp.py" in url
    assert enabled == 1
    assert json.loads(headers) == {
        "AGENT_VAULT_DATA": str(runner.vault_data),
        "LAZY_MCP_CLI": "opencode",
    }
    assert [preset["name"] for preset in _setting(db, "customPresets")] == [
        USER_PRESET["name"], "Nexgen Local",
    ]


def test_the_bootstrap_falls_back_to_the_engine_checkout(tmp_path: Path) -> None:
    runner = _runner(tmp_path, bootstrap_in="engine")
    db = _make_db(runner.home)

    unsloth_studio.align_unsloth_studio(runner)

    managed = [p for p in _setting(db, "customPresets") if p["name"] == "Nexgen Local"]
    assert managed[0]["params"]["systemPrompt"] == BOOTSTRAP


def test_a_studio_without_the_mcp_table_keeps_its_preset(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    db = _make_db(runner.home, with_mcp=False)

    actions = unsloth_studio.align_unsloth_studio(runner)

    assert [preset["name"] for preset in _setting(db, "customPresets")] == [
        USER_PRESET["name"], "Nexgen Local",
    ]
    assert actions and all("lazy-mcp" not in action for action in actions)


def test_vault_library_is_absent_without_its_url(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("VAULT_LIBRARY_URL", raising=False)
    monkeypatch.delenv("VAULT_MCP_TOKEN", raising=False)
    runner = _runner(tmp_path)
    db = _make_db(runner.home)

    unsloth_studio.align_unsloth_studio(runner)

    names = [row[0] for row in _rows(db, "SELECT display_name FROM mcp_servers")]
    assert names == ["lazy-mcp"]


def test_a_url_ending_in_slash_mcp_is_refused(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_LIBRARY_URL", "https://vault.example.invalid/mcp")
    monkeypatch.delenv("VAULT_MCP_TOKEN", raising=False)
    runner = _runner(tmp_path)
    db = _make_db(runner.home)

    unsloth_studio.align_unsloth_studio(runner)

    names = [row[0] for row in _rows(db, "SELECT display_name FROM mcp_servers")]
    assert names == ["lazy-mcp"]


def test_vault_library_is_registered_without_echoing_url_or_token(tmp_path: Path, monkeypatch) -> None:
    url = "https://vault.example.invalid/mcp-0123456789abcdef"
    token = "tok-" + "9" * 32
    monkeypatch.setenv("VAULT_LIBRARY_URL", url)
    monkeypatch.setenv("VAULT_MCP_TOKEN", token)
    runner = _runner(tmp_path)
    db = _make_db(runner.home)

    actions = unsloth_studio.align_unsloth_studio(runner)

    rows = _rows(db, "SELECT url, headers_json, is_enabled FROM mcp_servers WHERE display_name = ?", ("vault-library",))
    assert len(rows) == 1
    stored_url, headers, enabled = rows[0]
    assert stored_url == url
    assert json.loads(headers) == {"Authorization": f"Bearer {token}"}
    assert enabled == 1
    joined = " ".join(actions)
    assert url not in joined
    assert token not in joined


def test_an_invalid_studio_db_is_reported_not_raised(tmp_path: Path) -> None:
    runner = _runner(tmp_path)
    db = _studio_db(runner.home)
    db.parent.mkdir(parents=True, exist_ok=True)
    db.write_bytes(b"this is not a sqlite database")

    actions = unsloth_studio.align_unsloth_studio(runner)

    assert len(actions) == 1
    assert db.read_bytes() == b"this is not a sqlite database"


def test_is_installed_recognises_studio_footprints_only(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("nexgen_core.runtimes.unsloth.shutil.which", lambda name: None)
    runtime = UnslothRuntime()

    empty = tmp_path / "empty-home"
    empty.mkdir()
    assert runtime.is_installed(empty) is False

    with_db = tmp_path / "db-home"
    _make_db(with_db)
    assert runtime.is_installed(with_db) is True

    with_llama = tmp_path / "llama-home"
    (with_llama / ".unsloth" / "llama.cpp").mkdir(parents=True)
    assert runtime.is_installed(with_llama) is True

    monkeypatch.setattr("nexgen_core.runtimes.unsloth.shutil.which", lambda name: "/usr/local/bin/unsloth")
    assert runtime.is_installed(empty) is True


def test_the_sync_cycle_runs_the_alignment_on_every_platform(tmp_path: Path, monkeypatch) -> None:
    runner = _runner(tmp_path)
    calls: list[Path] = []
    monkeypatch.setattr(
        unsloth_studio, "align_unsloth_studio", lambda r: calls.append(r.home) or ["unsloth: aligned"]
    )
    monkeypatch.setattr(sys, "platform", "linux")

    actions = guard_instructions.align_local_model_runtime(runner)

    assert calls == [runner.home]
    assert actions == ["unsloth: aligned"]
