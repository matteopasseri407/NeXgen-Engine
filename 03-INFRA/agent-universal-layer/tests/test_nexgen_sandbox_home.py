"""The shared token-store helper follows the sandbox home."""
from __future__ import annotations

import sys
from pathlib import Path


INFRA = Path(__file__).resolve().parents[2]
if str(INFRA / "scripts") not in sys.path:
    sys.path.insert(0, str(INFRA / "scripts"))

from nexgen_local.connectors import token_store  # noqa: E402


def test_default_token_store_follows_nexgen_home(tmp_path, monkeypatch):
    sandbox = tmp_path / "sandbox"
    monkeypatch.setenv("NEXGEN_HOME", str(sandbox))
    monkeypatch.delenv("PROVIDER_TOKEN_DIR", raising=False)
    assert token_store.resolve_token_dir("PROVIDER_TOKEN_DIR", "provider") == sandbox / ".config" / "provider"


def test_an_explicit_token_dir_still_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox"))
    monkeypatch.setenv("PROVIDER_TOKEN_DIR", str(tmp_path / "elsewhere"))
    assert token_store.resolve_token_dir("PROVIDER_TOKEN_DIR", "provider") == tmp_path / "elsewhere"


def test_without_a_sandbox_the_real_home_is_used(monkeypatch):
    monkeypatch.delenv("NEXGEN_HOME", raising=False)
    monkeypatch.delenv("PROVIDER_TOKEN_DIR", raising=False)
    assert token_store.resolve_token_dir("PROVIDER_TOKEN_DIR", "provider") == Path.home() / ".config" / "provider"
