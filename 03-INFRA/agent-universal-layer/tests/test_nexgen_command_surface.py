"""La rete: ogni comando che il motore installa viene eseguito davvero.

Questa suite esiste perché la sua assenza è costata cara. Un test dichiarava
`vault-groom` risolto verificando che il file esistesse, avesse lo shebang e
comparisse in una lista. Il comando, eseguito, andava in TypeError alla prima
riga — con qualunque argomento, incluso nessuno. Un documento ufficiale lo
certificava come "RISOLTO".

La regola qui è una sola: se un nome finisce in `~/.local/bin`, qualcuno lo
invoca. Nessun test in questo file controlla che un file esista.
"""
from __future__ import annotations

import site
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import __version__
from nexgen_core.cli import build_parser
from nexgen_core.cli import main as nexgen_main
from nexgen_core.shims import LEGACY_ALIASES, PRIMARY

#: Quanto si concede a un comando per stampare il proprio aiuto. Un comando
#: che ci mette di più sta facendo lavoro che l'aiuto non dovrebbe fare.
HELP_TIMEOUT_SECONDS = 30


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    entry = SCRIPTS_DIR / "nexgen_core" / "cli" / "__init__.py"
    # Sandbox home su entrambe le semantiche: POSIX legge HOME, Windows la
    # ignora e vuole USERPROFILE (trovato sulla CI Windows come
    # "Could not determine home directory" per i verbi nuovi come `local`).
    # Inesistente in entrambi i casi: ermetico, mai la casa vera.
    fake_home = str(Path(tempfile.gettempdir()) / "nonexistent-home-for-tests")
    return subprocess.run(
        [sys.executable, str(entry), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        check=False, timeout=HELP_TIMEOUT_SECONDS,
        env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent-home-for-tests",
              "USERPROFILE": fake_home,
              # Same packages as the suite, wherever they are installed.
              "PYTHONUSERBASE": site.getuserbase(),
              # The child must speak UTF-8 whatever the host code page is,
              # or its accented help text is undecodable bytes here.
              "PYTHONUTF8": "1",
              # These tests read argparse's English words; the language is the machine's by default.
              "NEXGEN_LANG": "en"},
    )


def _verbs() -> list[str]:
    """I verbi di primo livello, letti dal parser invece che elencati a mano."""
    parser = build_parser()
    for action in parser._subparsers._group_actions:
        return sorted(action.choices)
    return []


def test_the_parser_declares_verbs_at_all():
    assert _verbs(), "nessun verbo registrato: il rilevamento è rotto, non il codice"


@pytest.mark.parametrize("verb", _verbs())
def test_every_verb_answers_for_help_without_a_traceback(verb: str):
    """Nessun verbo può morire prima di riuscire a spiegarsi.

    È esattamente il difetto che vault-groom aveva: non un errore di logica
    dentro il comando, ma un comando che non arriva a partire.
    """
    res = _run([verb, "--help"])
    assert "Traceback" not in res.stderr, f"'{verb} --help' è esploso:\n{res.stderr}"
    assert res.returncode == 0, f"'{verb} --help' esce con {res.returncode}:\n{res.stderr}"
    assert res.stdout.strip(), f"'{verb} --help' non stampa niente"


@pytest.mark.parametrize("alias", sorted(LEGACY_ALIASES))
def test_every_historical_name_still_reaches_a_real_command(alias: str):
    """Un nome ereditato che smette di funzionare lascia una macchina a metà.

    L'aggiornamento alla versione nuova lo esegue il comando della versione
    vecchia: se il nome non risolve più, l'aggiornamento si ferma a metà strada.
    """
    prefix = LEGACY_ALIASES[alias]
    res = _run([*prefix, "--help"])
    assert "Traceback" not in res.stderr, f"l'alias '{alias}' è esploso:\n{res.stderr}"
    assert res.returncode == 0, f"l'alias '{alias}' esce con {res.returncode}:\n{res.stderr}"


def test_the_primary_command_is_the_one_the_aliases_point_at():
    assert PRIMARY == "nexgen"
    assert PRIMARY not in LEGACY_ALIASES, "il comando vero non può essere anche un suo alias"


def test_no_argument_prints_help_and_succeeds():
    res = _run([])
    assert res.returncode == 0
    assert "usage:" in res.stdout.lower()


def test_an_unknown_verb_fails_without_a_traceback():
    res = _run(["questo-verbo-non-esiste"])
    assert res.returncode != 0
    assert "Traceback" not in res.stderr


def test_the_in_process_entry_point_matches_the_subprocess_one(capsys):
    """`main([])` e l'invocazione da riga di comando devono comportarsi uguale."""
    from nexgen_core import i18n

    i18n.set_language("en")
    try:
        assert nexgen_main([]) == 0
    finally:
        i18n.set_language(None)
    assert "usage:" in capsys.readouterr().out.lower()


def test_version_flag_prints_the_version_and_exits():
    res = _run(["--version"])
    assert res.returncode == 0
    # The channel is part of the answer (2026-10-17): a machine that follows
    # dev has to say so here, and this child has no state at all, so it is
    # the stable default.
    assert res.stdout.strip() == f"NeXgen Engine {__version__} (stable)"
    assert "Traceback" not in res.stderr


def test_a_lang_flag_before_release_still_runs_the_release_flow(capsys):
    """`nexgen --lang en release ...` è lo stesso comando di `nexgen release ...`.

    Il verbo `release` è registrato per l'aiuto ma non ha un `func`: con
    `--lang` davanti, la scorciatoia che lo delega non scattava e il
    dispatcher stampava l'aiuto uscendo 0, senza eseguire nulla.
    """
    assert nexgen_main(["--lang", "en", "release", "next-version", "2.16.0", "minor"]) == 0
    out = capsys.readouterr().out
    assert "2.17.0" in out, "il flusso release non è partito"


def test_action_marks_distinguish_error_warning_and_success():
    """Un warning non può uscire sotto la spunta che significa 'è andato'. """
    from nexgen_core.cli.engine import _action_mark

    assert _action_mark("[ERROR] something failed") == ("✗", "something failed")
    assert _action_mark("[ERRORE] qualcosa è fallito") == ("✗", "qualcosa è fallito")
    assert _action_mark("[WARN] could not read a file") == ("!", "could not read a file")
    assert _action_mark("Everything worked") == ("✓", "Everything worked")


def test_config_command_names_the_authoritative_remote(tmp_path: Path, monkeypatch, capsys):
    """`nexgen config authoritative_remote <name>` really writes remotes.yaml:
    the installer's message promises it, and the read-only reality of it was
    a silent no-op that left the user thinking they had named a remote."""
    from argparse import Namespace

    from nexgen_core.cli import engine as engine_cmds

    vault = tmp_path / "vault"
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(vault))
    # A maintainer shell may carry these: the test must never write the real
    # vault's remotes.yaml.
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    monkeypatch.delenv("KNOWLEDGE_VAULT_REMOTE", raising=False)
    monkeypatch.delenv("KNOWLEDGE_VAULT_MIRRORS", raising=False)

    rc = engine_cmds.cmd_config(Namespace(field="authoritative_remote", value="backup-b"))
    assert rc == 0
    out = capsys.readouterr().out
    assert "backup-b" in out

    remotes = vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml"
    assert "authoritative_remote: backup-b" in remotes.read_text(encoding="utf-8")

    # Reading it back works, and mirrors stay read-only from the command line.
    rc_show = engine_cmds.cmd_config(Namespace(field="authoritative_remote", value=None))
    assert rc_show == 0
    assert "backup-b" in capsys.readouterr().out
    rc_mirror = engine_cmds.cmd_config(Namespace(field="mirrors", value="somewhere"))
    assert rc_mirror == 2


def test_config_refuses_to_rewrite_a_malformed_remotes_yaml(tmp_path: Path, monkeypatch, capsys):
    """A remotes.yaml that does not parse may hold the user's mirrors and
    settings. Writing the authoritative remote must refuse and leave the file
    byte-for-byte as it was, instead of rewriting it from an empty document."""
    from argparse import Namespace

    from nexgen_core.cli import engine as engine_cmds

    vault = tmp_path / "vault"
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(vault))
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    monkeypatch.delenv("KNOWLEDGE_VAULT_REMOTE", raising=False)
    monkeypatch.delenv("KNOWLEDGE_VAULT_MIRRORS", raising=False)

    remotes = vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml"
    remotes.parent.mkdir(parents=True)
    original = b"authoritative_remote: oracle\nmirrors: [unclosed\n  - backup-a\n"
    remotes.write_bytes(original)

    rc = engine_cmds.cmd_config(Namespace(field="authoritative_remote", value="backup-b"))
    assert rc != 0
    assert "remotes.yaml" in capsys.readouterr().err
    assert remotes.read_bytes() == original


def test_tool_subcommands_display_help_with_their_specific_options():
    """`nexgen tool now --help`, `nexgen vault map --help` etc. devono mostrare i propri argomenti."""
    res_now = _run(["tool", "now", "--help"])
    assert res_now.returncode == 0
    assert "--format" in res_now.stdout or "--human" in res_now.stdout

    res_map = _run(["vault", "map", "--help"])
    assert res_map.returncode == 0
    assert "--check" in res_map.stdout or "--json" in res_map.stdout


def test_the_retired_firecrawl_verb_is_gone():
    """Search and scraping are an MCP connector now, not an engine subcommand."""
    res = _run(["tool", "firecrawl", "--help"])
    assert res.returncode != 0
    assert "invalid choice" in (res.stdout + res.stderr).lower()



@pytest.mark.parametrize("singular,plural,subcommand", [
    ("skill", "skills", "list"),
    ("module", "modules", "list"),
    ("tool", "tools", "now"),
    ("stack", "stacks", "status"),
])
def test_singular_and_plural_cli_aliases_resolve_identically(singular: str, plural: str, subcommand: str):
    """Sia la forma singolare sia la forma plurale devono risolvere lo stesso handler e rispondere."""
    parser = build_parser()
    args_sing = parser.parse_args([singular, subcommand])
    args_plur = parser.parse_args([plural, subcommand])
    assert args_sing.func.__code__ is args_plur.func.__code__

    res_sing = _run([singular, "--help"])
    res_plur = _run([plural, "--help"])
    assert res_sing.returncode == 0
    assert res_plur.returncode == 0
    assert "Traceback" not in res_sing.stderr
    assert "Traceback" not in res_plur.stderr


def test_inventory_survives_a_cp850_console(sandbox, monkeypatch):
    """L'inventario MCP e skill va a console: deve reggere cp850."""
    import io
    from types import SimpleNamespace

    from nexgen_core.cli import engine as engine_cli

    buf = io.BytesIO()
    out = io.TextIOWrapper(buf, encoding="cp850")
    monkeypatch.setattr(sys, "stdout", out)
    engine_cli.cmd_inventory(SimpleNamespace())
    out.flush()
    rendered = buf.getvalue().decode("cp850")
    assert "claude:" in rendered
    assert " - " in rendered


@pytest.mark.parametrize("argv", [
    ["doctor", "--fix", "--bogus"],
    ["doctor", "--verboose"],
    ["plan", "--bogus"],
    ["sync", "--unknown-flag"],
    ["mcp", "plan", "--bogus"],
    ["doctor", "stray"],
])
def test_unknown_options_are_rejected_with_exit_2(capsys, monkeypatch, argv: list[str]):
    """Commands without sub-parser delegation must reject unknown options instead of swallowing them."""
    from nexgen_core import i18n

    i18n.set_language("en")
    monkeypatch.setenv("NEXGEN_LANG", "en")
    try:
        rc = nexgen_main(argv)
    finally:
        i18n.set_language(None)
    assert rc == 2
    err = capsys.readouterr().err
    assert argv[-1] in err


def test_unknown_option_suggests_closest_flag(capsys, monkeypatch):
    from nexgen_core import i18n

    i18n.set_language("en")
    monkeypatch.setenv("NEXGEN_LANG", "en")
    try:
        rc = nexgen_main(["doctor", "--sumary"])
    finally:
        i18n.set_language(None)
    assert rc == 2
    err = capsys.readouterr().err
    assert "--sumary" in err
    assert "--summary" in err


@pytest.fixture(scope="module")
def _language_chosen_before_the_test():
    """What `_verbs()` does at collection on an Italian computer: the language is remembered before any test."""
    from nexgen_core import i18n

    i18n.set_language("it")
    yield
    i18n.set_language(None)


def test_a_language_remembered_before_a_test_does_not_decide_it(_language_chosen_before_the_test):
    from nexgen_core import i18n

    assert i18n.detect_language() == "en"
