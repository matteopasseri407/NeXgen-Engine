"""What Dreaming already proposed or refused does not come back until a note it rests on changes.

Every name and fact here is invented.
"""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.vault import dream, dream_diary  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault.dream_sources import collect  # noqa: E402
from test_nexgen_vault_dream import NOW, commit_file, config, init_bare  # noqa: E402


def _nights(tmp_path: Path, *, confirm: bool):
    """A Vault, and a function that runs the next night over it, always wanting the same note archived."""
    vault, home, state = init_bare(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    home.mkdir()
    commit_file(vault, "01-NOTES/fiera.md", "# Fiera\n\nLa fiera è passata.\n")
    cfg = config()
    night = [0]

    def run() -> dict:
        night[0] += 1
        now = NOW + timedelta(days=night[0])
        ref = collect(vault, home, cfg, dream.load_state(state / dream.STATE_FILE), now=now).notes[0].ref

        def ask(prompt: str) -> str:
            if "Vault notes (changed" in prompt:
                return json.dumps([{"op": "archivia", "ref": ref, "why": "conclusa"}])
            return json.dumps([{"confirm": confirm, "why": "motivo"}])

        dream.run(vault=vault, home=home, base_state=state, config=cfg, mode="proponi", ask=ask, now=now,
                  output=lambda _line: None)
        return dream_diary.read(state)

    return vault, run


def _same_again_until_it_changes(tmp_path: Path, confirm: bool, first: str):
    vault, run = _nights(tmp_path, confirm=confirm)

    one, two = run(), run()
    commit_file(vault, "01-NOTES/fiera.md", "# Fiera\n\nLa fiera è rimandata.\n")
    three = run()

    assert [d["operations"][0]["status"] for d in (one, two, three)] == [first, "skipped", first]
    assert two["proposal"] is None
    assert one["proposal"] in two["operations"][0]["reason"]


def test_a_pending_proposal_is_not_made_twice(tmp_path):
    _same_again_until_it_changes(tmp_path, True, "valid")


def test_a_refused_one_is_not_asked_again(tmp_path):
    _same_again_until_it_changes(tmp_path, False, "invalid")
