"""State files of retired features go, by exact name; a retired machine role becomes the one that replaced it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import retired_leftovers, roles  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.paths import resolve_state_dir  # noqa: E402 - sys.path shim for cloned checkout

ORPHANS = ("openclaw-adopt-state.json", "agy-usage.json", "nexgen/ccusage-openclaw.json",
           "nexgen/tokscale-usage.json", "nexgen/update-status.json")
KEPT = ("agent-healthcheck.state", "nexgen/third-party-status.json", "nexgen/agy-usage.json",
        "openclaw-adopt-state.json.mine")


def _put(state: Path, relative: str, text: str = "{}") -> Path:
    path = state / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _retire(home: Path) -> None:
    retired_leftovers.retire(home, resolve_state_dir(home), lambda _line: None)


def test_only_the_exact_orphans_are_removed(tmp_path):
    state = resolve_state_dir(tmp_path)
    orphans = [_put(state, name) for name in ORPHANS]
    kept = [_put(state, name) for name in KEPT]

    _retire(tmp_path)

    assert [path for path in orphans if path.exists()] == []
    assert [path for path in kept if not path.exists()] == []


@pytest.mark.parametrize("retired", ["standalone", "node"])
def test_a_retired_role_is_recorded_as_workstation(tmp_path, retired):
    path = _put(resolve_state_dir(tmp_path), "nexgen/role.json", json.dumps({"role": retired}))

    _retire(tmp_path)

    assert json.loads(path.read_text(encoding="utf-8")) == {"role": "workstation"}
    assert roles.declared_role(tmp_path) == "workstation"


@pytest.mark.parametrize("content", ['{"role": "server"}', '{"role": "laptop"}', "not json", '["standalone"]'])
def test_any_other_role_file_is_left_as_it_is(tmp_path, content):
    path = _put(resolve_state_dir(tmp_path), "nexgen/role.json", content)

    _retire(tmp_path)

    assert path.read_text(encoding="utf-8") == content
