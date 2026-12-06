"""The hourly beat applies what the guardian cleared and says so: three settings, no news, no noise."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core import thirdparty_publish  # noqa: E402
from nexgen_core import thirdparty_summary as summary  # noqa: E402
from nexgen_core.depwatch import PinFinding  # noqa: E402
from nexgen_core.thirdparty_bump import auto_apply  # noqa: E402
from nexgen_core.thirdparty_update import beat_tiers  # noqa: E402

PIN_A, HEAD_A = "a" * 40, "b" * 40
DIRS = ("03-INFRA", "agent-universal-layer")


@pytest.fixture(autouse=True)
def _english_and_no_network(monkeypatch):
    i18n.set_language("en")
    monkeypatch.delenv("NEXGEN_THIRDPARTY_AUTO", raising=False)
    monkeypatch.delenv("NEXGEN_THIRDPARTY_PUBLISH", raising=False)
    published: list[list[str]] = []
    monkeypatch.setattr(thirdparty_publish, "publish_manifests",
                        lambda vault, files, message: published.append([f.name for f in files]) or (True, ""))
    yield published
    i18n.set_language(None)


def _vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    (vault.joinpath(*DIRS, "skills")).mkdir(parents=True)
    (vault.joinpath(*DIRS, "mcp")).mkdir(parents=True)
    vault.joinpath(*DIRS, "skills", "skills.manifest.yaml").write_text(
        f"schema_version: 1\nskills:\n  demo:\n    origin: github\n    repo: o/r\n    commit: {PIN_A}\n    targets: [claude]\n",
        encoding="utf-8")
    vault.joinpath(*DIRS, "mcp", "manifest.yaml").write_text(
        "schema_version: 1\nservers:\n"
        "  small:\n    command: npx\n    args: [\"-y\", \"small-pkg@1.0.0\"]\n    targets: [claude]\n"
        "  big:\n    command: npx\n    args: [\"-y\", \"big-pkg@1.0.0\"]\n    targets: [claude]\n",
        encoding="utf-8")
    return vault


def _item(what: str, pinned: str, upstream: str, target: dict, plain: str = "p") -> dict:
    return {"what": what, "pinned": pinned, "upstream": upstream, "reasons": ["x"], "plain": plain, "target": target}


def _payload() -> dict:
    return {
        "checked_at": 9999999999.0,
        "auto": [_item("skill 'demo' (github o/r)", PIN_A, HEAD_A,
                       {"kind": "git-commit", "skill": "demo", "repo": "o/r", "field": "commit", "scope": "."})],
        "batch": [_item("MCP server 'small' (npm small-pkg)", "1.0.0", "1.0.1",
                        {"kind": "npm-version", "manifest": "mcp", "server": "small", "package": "small-pkg"})],
        "hold": [_item("MCP server 'big' (npm big-pkg)", "1.0.0", "1.1.0",
                       {"kind": "npm-version", "manifest": "mcp", "server": "big", "package": "big-pkg"},
                       plain="Novità dentro")],
    }


def _texts(vault: Path) -> tuple[str, str]:
    return (vault.joinpath(*DIRS, "skills", "skills.manifest.yaml").read_text(encoding="utf-8"),
            vault.joinpath(*DIRS, "mcp", "manifest.yaml").read_text(encoding="utf-8"))


def _beat(tmp_path: Path, vault: Path, payload: dict | None = None, **kw) -> dict:
    return auto_apply(payload if payload is not None else _payload(), vault, tmp_path / "home",
                      tmp_path / "state", sync=False, **kw)


def test_the_setting_has_three_values_and_all_is_the_default():
    assert beat_tiers({}) == ("auto", "batch")
    assert beat_tiers({"NEXGEN_THIRDPARTY_AUTO": "all"}) == ("auto", "batch")
    assert beat_tiers({"NEXGEN_THIRDPARTY_AUTO": "auto"}) == ("auto",)
    for value in ("off", "0", "false", "no", "none", "OFF"):
        assert beat_tiers({"NEXGEN_THIRDPARTY_AUTO": value}) == ()


def test_by_default_the_beat_applies_auto_and_batch_and_leaves_the_hold(tmp_path: Path, _english_and_no_network):
    vault = _vault(tmp_path)
    result = _beat(tmp_path, vault)
    skills, mcp = _texts(vault)
    assert HEAD_A in skills and "small-pkg@1.0.1" in mcp and "big-pkg@1.0.0" in mcp
    assert result["ok"] is True and result["applied"] == 2 and result["waiting"] == 1
    saved = summary.read_state(tmp_path / "state")["last"]
    assert {u["name"] for u in saved["updated"]} == {"demo", "small"}
    assert saved["waiting"][0]["name"] == "big" and saved["published"] is True
    assert _english_and_no_network == [["skills.manifest.yaml", "manifest.yaml"]]


def test_auto_only_leaves_the_batch_waiting(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NEXGEN_THIRDPARTY_AUTO", "auto")
    vault = _vault(tmp_path)
    result = _beat(tmp_path, vault)
    skills, mcp = _texts(vault)
    assert HEAD_A in skills and "small-pkg@1.0.0" in mcp
    assert result["applied"] == 1 and result["waiting"] == 2


def test_off_applies_nothing_but_still_records_what_waits(tmp_path: Path, monkeypatch, _english_and_no_network):
    monkeypatch.setenv("NEXGEN_THIRDPARTY_AUTO", "off")
    vault = _vault(tmp_path)
    before = _texts(vault)
    result = _beat(tmp_path, vault)
    assert _texts(vault) == before and result["applied"] == 0 and result["waiting"] == 3
    assert {w["name"] for w in summary.read_state(tmp_path / "state")["last"]["waiting"]} == {"demo", "small", "big"}
    assert _english_and_no_network == []


def test_a_beat_with_nothing_new_writes_nothing(tmp_path: Path):
    vault = _vault(tmp_path)
    _beat(tmp_path, vault)
    path = summary.state_path(tmp_path / "state")
    before = path.read_bytes()
    only_hold = {"checked_at": 1.0, "auto": [], "batch": [], "hold": _payload()["hold"]}
    result = _beat(tmp_path, vault, only_hold)
    assert result["applied"] == 0 and path.read_bytes() == before


def test_an_empty_verdict_file_is_the_old_quiet_answer(tmp_path: Path):
    assert _beat(tmp_path, _vault(tmp_path), {"auto": [], "batch": [], "hold": []}) == {"ok": True, "applied": 0}


def test_what_the_publisher_withdrew_rides_along_from_the_watch_sidecar(tmp_path: Path):
    import json

    vault = _vault(tmp_path)
    sidecar = tmp_path / "state" / "nexgen" / "third-party-status.json"
    sidecar.parent.mkdir(parents=True)
    sidecar.write_text(json.dumps({"checked_at": 1.0, "pins": [
        {"what": "MCP server 'small' (npm small-pkg)", "kind": "npm-version", "pinned": "1.0.0",
         "upstream": "1.0.0", "stale": False, "deprecated": "use the new name"}]}), encoding="utf-8")
    _beat(tmp_path, vault)
    assert summary.read_state(tmp_path / "state")["last"]["retired"][0]["name"] == "small"
