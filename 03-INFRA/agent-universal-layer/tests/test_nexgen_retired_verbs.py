"""I verbi tolti nella 4.0 dicono una riga e escono 2, invece di sparire in "invalid choice".

`council`, `quota`, `models` e `openclaw` esistevano e ora non sono più registrati: chi li ha nelle dita (o in uno
script, o in un hook) riceveva un errore di argparse che non dice né cosa è successo né cosa fare. La riga deve
stare su stderr, essere una sola, e sostituire il verbo con quello che c'è al suo posto: Orca per consiglio, quote
e modelli, niente per OpenClaw. Stesso schema dello stub `update-notifier`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.cli import main as nexgen_main  # noqa: E402

#: Ogni verbo tolto, e la parola che deve comparire nella riga che lo sostituisce.
RETIRED = {
    "council": "Orca",
    "quota": "Orca",
    "models": "Orca",
    "openclaw": "nothing",
}


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.mark.parametrize("verb", sorted(RETIRED))
def test_a_removed_verb_says_what_replaced_it_and_exits_2(verb: str, capsys):
    assert nexgen_main([verb]) == 2

    captured = capsys.readouterr()
    assert captured.out == "", "la spiegazione va su stderr, non nel flusso dei dati"
    lines = captured.err.strip().splitlines()
    assert len(lines) == 1, f"una riga sola, non {len(lines)}"
    assert verb in lines[0] and "4.0" in lines[0]
    assert RETIRED[verb] in lines[0]


def test_the_removed_verb_still_answers_when_arguments_follow(capsys):
    """Chi lo invoca con un argomento (`council list`) merita la stessa riga."""
    assert nexgen_main(["council", "list", "--json"]) == 2

    assert "council" in capsys.readouterr().err


def test_a_real_verb_is_unaffected(capsys):
    assert nexgen_main(["tool", "update-notifier"]) == 0
    assert capsys.readouterr().err == ""


def test_the_old_chrome_tool_verb_says_where_the_browser_went_and_exits_2(capsys):
    """`agent-chrome --heal` ran `nexgen tool chrome --heal`: a launcher an older engine left behind still gets one line."""
    assert nexgen_main(["tool", "chrome", "--heal"]) == 2

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.strip().splitlines()
    assert len(lines) == 1 and "Playwright Extension" in lines[0]
