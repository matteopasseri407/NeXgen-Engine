"""Dreaming proposes only what the Vault does not already say: four invented nights, one fake model.

The fake model behaves like the one that failed: it proposes every bot row, into the note it
was told to pick, copying the bot's words. What must stop the three bad ones is the engine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.vault import dream, dream_diary  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault.dream_config import DreamConfig  # noqa: E402
from nexgen_core.vault.dream_ops import plan  # noqa: E402
from nexgen_core.vault.dream_sources import DreamState, collect  # noqa: E402
from test_nexgen_vault_dream import NOW, commit_file, config, init_bare, memory  # noqa: E402

def _long(opening: str, last: str) -> str:
    """One long paragraph, as people write them: the sentence that matters comes well past 600 characters."""
    filler = " ".join(
        f"Appunto {index}: si riordinano scaffali, etichette e attrezzi secondo il solito giro." for index in range(1, 12))
    return f"{opening} {filler} {last}"


ALREADY_SERRA = "La pompa dell'irrigazione in serra è stata cambiata il 4 marzo."
ALREADY_FURGONE = "Per il furgone la revisione in officina Bianchi ricorre ogni 18 mesi."
OTHER_DATE = "La fiera di Villanova si tiene il 14 maggio."

NOTES = {
    "01-NOTES/serra.md": "# Serra\n\n" + _long("La serra sta dietro il capannone.", ALREADY_SERRA) + "\n",
    "01-NOTES/furgone.md": "# Mezzi\n\n## Furgone\n\n" + _long("Il furgone è bianco.", ALREADY_FURGONE) + "\n",
    "01-NOTES/calendario.md": "# Calendario\n\n" + _long("Villanova ospita diverse fiere.", OTHER_DATE) + "\n",
    "01-NOTES/stand.md": "# Stand\n\nLo stand è un gazebo pieghevole con due tavoli.\n",
    "01-NOTES/fornitori.md": "# Fornitori\n\nLe cassette si conservano impilate in fondo al magazzino.\n",
}
ROWS = {
    "01-NOTES/serra.md": "Il 4 marzo abbiamo sostituito la pompa che irriga la serra.",
    "01-NOTES/furgone.md": "Il furgone va in revisione dall'officina Bianchi con cadenza di 18 mesi.",
    "01-NOTES/stand.md": "La fiera di Villanova si tiene il 21 maggio.",
    "01-NOTES/fornitori.md": "Le cassette nuove le consegna la cooperativa Aurora ogni martedì.",
}


def _world(tmp_path: Path) -> tuple[Path, Path, DreamConfig]:
    vault, home = init_bare(tmp_path / "vault"), tmp_path / "home"
    for rel, text in NOTES.items():
        commit_file(vault, rel, text)
    memory(home, list(ROWS.values()))
    return vault, home, config()


def _night(tmp_path: Path, extra: list[dict] | None = None) -> tuple[dict, str]:
    """One proposal-only pass; return the diary and the prompt the model received."""
    vault, home, cfg = _world(tmp_path)
    collected = collect(vault, home, cfg, DreamState(), now=NOW)
    notes = {note.rel: note.ref for note in collected.notes}
    targets = {text: rel for rel, text in ROWS.items()}
    reply = [{"op": "aggiungi", "ref": item.ref, "target": notes[targets[item.text]], "text": item.text,
              "why": "La nota non lo registra ancora."} for item in collected.rows]
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return json.dumps(extra if extra is not None else reply)

    state = tmp_path / "state"
    assert dream.run(vault=vault, home=home, base_state=state, config=cfg, mode="proponi", ask=ask,
                     now=NOW, output=lambda _line: None) == 0
    return dream_diary.read(state), prompts[0]


def test_only_the_new_fact_is_left_to_approve(tmp_path):
    diary, _ = _night(tmp_path)
    verdicts = {op["refs"][0]: op["status"] for op in diary["operations"]}
    reasons = {op["refs"][0]: op["reason"] for op in diary["operations"]}

    # m1 and m2 are already written past the excerpt, m3 disagrees on the date, m4 is new
    assert verdicts == {"m1": "invalid", "m2": "invalid", "m3": "conflict", "m4": "valid"}
    assert reasons["m1"] == "This fact is already in the target note."


def test_a_conflict_carries_both_versions_and_the_note_that_disagrees(tmp_path):
    diary, _ = _night(tmp_path)
    [conflict] = [op for op in diary["operations"] if op["status"] == "conflict"]

    assert conflict["versions"] == {
        "proposed": "La fiera di Villanova si tiene il 21 maggio.",
        "recorded": OTHER_DATE,
        "note": "01-NOTES/calendario.md",
    }


def test_the_model_sees_the_sentences_that_sit_beyond_the_note_excerpt(tmp_path):
    _, prompt = _night(tmp_path)

    for sentence in (ALREADY_SERRA, ALREADY_FURGONE, OTHER_DATE):
        assert sentence in prompt


def test_the_model_may_report_a_conflict_itself(tmp_path):
    diary, _ = _night(tmp_path, extra=[{"op": "conflitto", "ref": "m3", "target": "s999", "why": "date diverse"}])

    assert diary["operations"][0]["status"] == "invalid"


def _check(tmp_path, monkeypatch, vault: Path, home: Path) -> int:
    monkeypatch.setattr(dream, "resolve_vault_data", lambda: vault)
    monkeypatch.setattr(dream, "resolve_state_dir", lambda: tmp_path / "state")
    monkeypatch.setattr(dream, "resolve_home", lambda: home)
    override = tmp_path / "dream.yaml"
    override.write_text(json.dumps({"model": {"command": [sys.executable]}}), encoding="utf-8")
    return dream.main(["--check", "--config", str(override)])


def test_check_exits_differently_for_work_nothing_and_broken(tmp_path, monkeypatch, capsys):
    vault, home, _ = _world(tmp_path)
    empty = init_bare(tmp_path / "empty")

    assert _check(tmp_path, monkeypatch, vault, home) == 0
    assert _check(tmp_path, monkeypatch, empty, tmp_path / "nobody") == 1
    capsys.readouterr()
    assert _check(tmp_path, monkeypatch, tmp_path / "gone", home) == 2
    assert "Vault folder does not exist" in capsys.readouterr().out


def test_a_crashing_check_is_an_error_and_stays_in_the_diary(tmp_path, monkeypatch):
    vault, home, _ = _world(tmp_path)
    base = tmp_path / "state" / dream.STATE_NAME
    base.mkdir(parents=True)
    (base / "state.json").write_text('{"unexpected": 1}', encoding="utf-8")

    assert _check(tmp_path, monkeypatch, vault, home) == 2
    assert "TypeError" in dream_diary.read(base)["error"]


@pytest.mark.parametrize("reply, sent, received", [
    ({"result": "[]", "usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 7}}, 100, 7),
    ({"choices": [{"message": {"content": "[]"}}], "usage": {"prompt_tokens": 40, "completion_tokens": 3}}, 40, 3),
    ([], None, None),
])
def test_the_diary_counts_the_calls_and_the_tokens_the_provider_reports(tmp_path, reply, sent, received):
    diary, _ = _night(tmp_path, extra=reply)

    assert diary["model"] == {"calls": 1, "input_tokens": sent, "output_tokens": received}
    assert diary["operations"] == []


@pytest.mark.parametrize("proposed, status", [
    ("Il telaio del forno misura 1366 × 608 mm.", "invalid"),
    ("Il telaio del forno misura 1366 × 640 mm.", "conflict"),
    ("La consegna del forno è il 2 aprile 2027.", "conflict"),
    ("Il forno è stato collaudato il 12 marzo.", "valid"),
])
def test_values_decide_between_repeated_different_and_new(tmp_path, proposed, status):
    vault, home = init_bare(tmp_path / "vault"), tmp_path / "home"
    commit_file(vault, "01-NOTES/forno.md",
                "# Forno\n\nIl telaio del forno\nmisura 1366 × 608 mm.\n\n"
                "La consegna del forno è il 2026-04-02. Il forno è stato ordinato il 12 marzo.\n")
    memory(home, ["riga"])
    cfg = config()
    collected = collect(vault, home, cfg, DreamState(), now=NOW)
    entry = {"op": "aggiungi", "ref": "m1", "target": collected.notes[0].ref, "text": proposed}

    [operation] = plan([entry], collected, vault, cfg, "2026-12-11")

    assert operation.status == status
