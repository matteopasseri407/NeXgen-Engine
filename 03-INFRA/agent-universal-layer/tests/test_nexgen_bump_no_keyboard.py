"""The older one-question bump, when nobody can type the answer."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_nexgen_bump import _demo_three_item, _vault  # noqa: E402 - the same pretend vault and pin

from nexgen_core.thirdparty_bump import bump_batch  # noqa: E402 - sys.path shim from the module above


def test_bump_batch_without_a_keyboard_fails_and_names_the_command(tmp_path: Path, capsys):
    vault = _vault(tmp_path)
    state = tmp_path / "state"
    (state / "nexgen").mkdir(parents=True)
    payload = {"checked_at": 9999999999.0, "auto": [], "batch": [_demo_three_item()], "hold": []}
    (state / "nexgen" / "third-party-guard.json").write_text(json.dumps(payload), encoding="utf-8")
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    before = manifest.read_bytes()

    def nobody_there(_prompt=""):
        raise EOFError

    rc = bump_batch(home=tmp_path / "home", vault_data=vault, state_dir=state,
                    input_fn=nobody_there, sync=False)

    assert rc == 2
    assert "nexgen skills update --approve <" in capsys.readouterr().err
    assert manifest.read_bytes() == before
