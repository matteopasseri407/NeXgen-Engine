"""A note is merged or archived only after the model read all of it, and a merge loses nothing.

Every name and fact here is invented.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.vault import dream, dream_apply, dream_diary  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault.dream_sources import DreamState, collect  # noqa: E402
from test_nexgen_vault_dream import NOW, commit_file, commits, config, init_bare  # noqa: E402

VITAL = "La chiave di riserva del magazzino è sotto il secondo gradino."


def _long(middle: str, size: int = 6000) -> str:
    """A note of about `size` characters with one sentence in its middle."""
    line = "Appunto di giro: si riordinano scaffali, etichette e attrezzi secondo il solito.\n\n"
    half = line * (size // 2 // len(line))
    return f"# Magazzino\n\n{half}{middle}\n\n{half}"


def _night(tmp_path: Path, text: str, *, operation: str = "archivia", model=None) -> tuple[dict, list[str]]:
    """One proposal-only pass where the model wants the note gone unless it reads `VITAL`."""
    vault, home = init_bare(tmp_path / "vault"), tmp_path / "home"
    home.mkdir()
    commit_file(vault, "01-NOTES/magazzino.md", text)
    commit_file(vault, "01-NOTES/deposito.md", "# Deposito\n\nIl deposito sta al piano terra.\n")
    cfg = config()
    refs = {note.rel: note.ref for note in collect(vault, home, cfg, DreamState(), now=NOW).notes}
    note = refs["01-NOTES/magazzino.md"]
    entry = ({"op": "archivia", "ref": note, "why": "finita"} if operation == "archivia"
             else {"op": "unisci", "source": note, "target": refs["01-NOTES/deposito.md"], "why": "stesso tema"})
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        if len(prompts) == 1:
            return json.dumps([entry])
        if model:
            return model(prompt)
        live = VITAL in prompt
        return json.dumps([{"confirm": not live, "why": "c'è la chiave di riserva" if live else "niente di vivo"}])

    state = tmp_path / "state"
    dream.run(vault=vault, home=home, base_state=state, config=cfg, mode="proponi", ask=ask, now=NOW,
              output=lambda _line: None)
    return dream_diary.read(state), prompts


@pytest.mark.parametrize("operation", ["archivia", "unisci"])
def test_the_model_reads_the_middle_of_a_long_note_before_it_goes(tmp_path, operation):
    diary, prompts = _night(tmp_path, _long(VITAL), operation=operation)

    assert VITAL not in prompts[0]
    assert any(VITAL in prompt for prompt in prompts[1:])
    [op] = diary["operations"]
    assert op["status"] == "invalid" and "chiave di riserva" in op["reason"]
    assert diary["model"]["calls"] == len(prompts)


def test_a_note_longer_than_one_call_is_read_in_parts_and_every_part_must_agree(tmp_path):
    diary, prompts = _night(tmp_path, _long(VITAL, 30000))

    assert len(prompts) > 2
    assert diary["operations"][0]["status"] == "invalid"


def test_a_note_read_whole_and_found_finished_is_still_proposed(tmp_path):
    diary, _ = _night(tmp_path, _long("Il giro di primavera è concluso.", 30000))

    assert diary["operations"][0]["status"] == "valid"


@pytest.mark.parametrize("reply, reason", [("[]", "did not confirm"), ('{"a": 1}', "could not read")])
def test_without_a_clear_yes_nothing_is_proposed(tmp_path, reply, reason):
    diary, _ = _night(tmp_path, _long("Fine."), model=lambda _prompt: reply)

    assert diary["operations"][0]["status"] in ("invalid", "skipped")
    assert reason in diary["operations"][0]["reason"]


def test_a_note_too_long_to_read_whole_is_left_alone(tmp_path):
    diary, prompts = _night(tmp_path, _long("Fine.", 90000))

    assert len(prompts) == 1
    assert diary["operations"][0]["status"] == "invalid"
    assert "too long" in diary["operations"][0]["reason"]


SOURCE = """# Caldaia

Il tecnico passa il 4 marzo. La pressione giusta è 1,5 bar.

Lo schema sta in impianti/caldaia.pdf.

```
riavvia-caldaia --dolce
```

Vedi [[01-NOTES/deposito]].

Il locale è stretto.
"""


def test_every_sentence_that_carries_something_must_be_in_the_note_that_stays():
    missing = dream_apply.lost(SOURCE, "# Deposito\n\nIl tecnico passa il 4 marzo. Il locale è stretto.\n")

    assert missing == [
        "La pressione giusta è 1,5 bar.",
        "Lo schema sta in impianti/caldaia.pdf.",
        "``` riavvia-caldaia --dolce ```",
        "Vedi [[01-NOTES/deposito]].",
    ]
    assert dream_apply.lost(SOURCE, "# Deposito\n\n" + SOURCE) == []


def test_a_merge_that_loses_a_figure_is_refused_with_the_missing_sentence(tmp_path, monkeypatch):
    vault, home, state = init_bare(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    home.mkdir()
    commit_file(vault, "01-NOTES/caldaia.md", SOURCE.replace("Vedi [[01-NOTES/deposito]].", ""))
    commit_file(vault, "01-NOTES/deposito.md", "# Deposito\n\nIl deposito sta al piano terra.\n")
    cfg = config()
    refs = {note.rel: note.ref for note in collect(vault, home, cfg, DreamState(), now=NOW).notes}
    reply = [{"op": "unisci", "source": refs["01-NOTES/caldaia.md"], "target": refs["01-NOTES/deposito.md"]}]
    # a merge writer that summarizes: it keeps the target and drops what it absorbed
    monkeypatch.setattr(dream_apply, "merged_text", lambda target, _body, _source: target)
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    before = commits(vault)

    dream.run(vault=vault, home=home, base_state=state, config=cfg, mode="applica", now=NOW,
              ask=lambda prompt: json.dumps(reply if "Bot memory rows" in prompt else [{"confirm": True}]),
              output=lambda _line: None)

    [op] = dream_diary.read(state)["operations"]
    assert op["status"] == "invalid" and "impianti/caldaia.pdf" in op["reason"]
    assert commits(vault) == before and (vault / "01-NOTES/caldaia.md").is_file()
