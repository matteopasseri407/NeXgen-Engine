"""`doctor --fix --dry-run` says what would change and writes nothing; `--dry-run` alone is refused."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import doctor as doctor_mod, i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import build_parser  # noqa: E402

ENGINE = SCRIPTS_DIR.parent


def _files(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def test_the_preview_lists_the_edits_and_every_file_stays_as_it_was(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(i18n, "_language", "en")
    vault = tmp_path / "vault"
    layer = vault / "03-INFRA" / "agent-universal-layer"
    (layer / "skills").mkdir(parents=True)
    (layer / "skills" / "skills.manifest.yaml").write_text(
        "skills:\n  nexgen-doctor:\n    origin: engine\n    targets: [claude]\n", encoding="utf-8")
    (layer / "modules.state.yaml").write_text("modules:\n  council: local\n", encoding="utf-8")
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=ENGINE, state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod, "Doctor", lambda: doc)
    before = _files(tmp_path)

    args = build_parser().parse_args(["doctor", "--fix", "--dry-run", "--json"])
    assert args.func(args) == 0

    data = json.loads(capsys.readouterr().out)
    assert (data["ok"], data["changed"], data["dry_run"]) == (True, False, True)
    assert {"file": "modules.state.yaml", "module": "council"} in data["repairs"]
    assert any(item.get("added") == "nexgen-secrets" for item in data["repairs"])
    assert _files(tmp_path) == before


def test_dry_run_without_fix_is_refused_with_the_reason(monkeypatch, capsys) -> None:
    monkeypatch.setattr(i18n, "_language", "en")
    monkeypatch.setattr(doctor_mod, "Doctor", lambda: (_ for _ in ()).throw(AssertionError("the doctor ran")))

    args = build_parser().parse_args(["doctor", "--dry-run", "--json"])
    assert args.func(args) == 2

    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False and "'--fix'" in data["error"] and "--fix --dry-run" in data["remedy"]
