"""L'installazione che arriva fino in fondo, senza un assistente nel mezzo.

Il paradosso d'ingresso: per installare NeXgen serviva già un assistente
funzionante, perché l'ultimo passo diceva di incollare `INIT.md` in una CLI
capace di modificare file. Chi non ne aveva ancora uno si fermava alla prima
mossa, e un'azienda non incolla documenti dentro agenti.

Dei sette passi di `INIT.md` uno solo richiede davvero una conversazione —
offrire di portare dentro i documenti dell'utente, dichiarato facoltativo.
Gli altri sei sono meccanici, e il meccanico sta nel codice.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
REPO_ROOT = SCRIPTS_DIR.parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.first_run import (
    describe_host,
    seed_skill_manifest,
    write_remotes,
    write_user_profile,
)


def _vault(tmp_path: Path) -> Path:
    """Un vault come quello che l'utente si ritrova appena clonato."""
    vault = tmp_path / "vault"
    (vault / "99-INDEX").mkdir(parents=True, exist_ok=True)
    (vault / "99-INDEX" / "USER-PROFILE.md").write_text(
        (REPO_ROOT / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    skills = vault / "03-INFRA" / "agent-universal-layer" / "skills"
    skills.mkdir(parents=True)
    (skills / "skills.manifest.yaml.example").write_text("skills: {}\n", encoding="utf-8")
    return vault


def test_the_profile_is_filled_from_the_answers(tmp_path):
    vault = _vault(tmp_path)

    written, message = write_user_profile(
        vault, profile="MINIMAL", clis=["claude"], machines="primary (this one)"
    )

    assert written, message
    text = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "- **profile**: `MINIMAL`" in text
    assert "- **clis**: `claude`" in text
    assert "- **sync_method**: `manual`" in text, "una macchina sola non usa il provisioner"
    assert "[MINIMAL | MULTI]" not in text, "il segnaposto deve essere sparito"


def test_the_note_addressed_to_the_installing_agent_goes_away(tmp_path):
    """Il muro era scritto dentro il file: «NOTE FOR THE INSTALLER AGENT»."""
    vault = _vault(tmp_path)
    write_user_profile(vault, profile="MINIMAL", clis=["claude"], machines="primary")

    text = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "NOTE FOR THE INSTALLER AGENT" not in text


def test_a_profile_someone_already_filled_is_never_overwritten(tmp_path):
    vault = _vault(tmp_path)
    write_user_profile(vault, profile="MULTI", clis=["claude", "codex"], machines="due")

    written, message = write_user_profile(
        vault, profile="MINIMAL", clis=["opencode"], machines="una"
    )

    assert not written, "la seconda passata non deve toccare niente"
    text = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "`MULTI`" in text and "`MINIMAL`" not in text, message


def test_the_host_is_described_without_inventing_anything(tmp_path):
    described = describe_host()
    assert described and "[" not in described, "niente segnaposto residui"
    assert "FILL IN" not in described


def test_one_machine_means_there_is_no_remote_to_publish_to(tmp_path):
    """Il rosso falso più grosso per un estraneo.

    Chi installa su una macchina sola resta con `origin` che punta al repo
    pubblico del progetto, e da lì in poi ogni controllo gli chiede di
    pubblicarci sopra le sue note private: due guasti rossi su
    un'installazione corretta.
    """
    vault = _vault(tmp_path)

    written, _message = write_remotes(vault, profile="MINIMAL")

    assert written
    text = (vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml").read_text(
        encoding="utf-8"
    )
    assert "authoritative_remote: local" in text


def test_the_services_answer_does_not_decide_the_remote(tmp_path):
    """Distinzione che avevo sbagliato: dove girano i connettori non dice
    niente su quante macchine ci sono da raggiungere. Il file risultante
    dipende dal profilo e dai remoti che esistono, mai dai servizi.
    """
    first, second = _vault(tmp_path / "a"), _vault(tmp_path / "b")

    write_remotes(first, profile="MINIMAL")
    write_remotes(second, profile="MINIMAL")

    path = Path("03-INFRA") / "agent-universal-layer" / "sync" / "remotes.yaml"
    assert (first / path).read_text(encoding="utf-8") == (second / path).read_text(encoding="utf-8")


def test_an_existing_remotes_file_is_left_alone(tmp_path):
    vault = _vault(tmp_path)
    sync = vault / "03-INFRA" / "agent-universal-layer" / "sync"
    sync.mkdir(parents=True)
    (sync / "remotes.yaml").write_text("authoritative_remote: oracle\nmirrors: []\n", encoding="utf-8")

    written, _message = write_remotes(vault, profile="MINIMAL")

    assert not written
    assert "oracle" in (sync / "remotes.yaml").read_text(encoding="utf-8")


def test_the_skill_manifest_is_seeded_once(tmp_path):
    """Il motore non lo ricrea mai da sé — ma qualcuno deve metterlo la prima
    volta, e finora era un passo di INIT.md, cioè un assistente."""
    vault = _vault(tmp_path)

    written, _message = seed_skill_manifest(vault)
    target = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    assert written and target.is_file()

    target.write_text("skills: {}\n# scelta deliberata\n", encoding="utf-8")
    written_again, _message = seed_skill_manifest(vault)
    assert not written_again, "una seconda passata cancellerebbe una scelta deliberata"
    assert "scelta deliberata" in target.read_text(encoding="utf-8")


def _git_vault(tmp_path):
    """Un vault che è davvero un repository, come quello di chi ha clonato."""
    import subprocess

    vault = _vault(tmp_path)
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"],
                 ["config", "user.name", "t"], ["add", "-A"],
                 ["commit", "-qm", "vault"]):
        subprocess.run(["git", "-C", str(vault), *args], check=True,
                       capture_output=True, timeout=60)
    return vault


def test_the_installer_records_its_own_writes_before_aligning(tmp_path):
    """Altrimenti l'installazione sabota se stessa.

    L'allineamento si rifiuta di lavorare su un vault con modifiche non
    salvate, e fa bene. Ma i file che l'installer scrive sono contenuto del
    vault, e un vault è un repository git proprio perché il suo contenuto
    venga registrato. Senza questo passo la prima installazione MULTI si
    bloccava sulle proprie scritture.
    """
    import subprocess

    from nexgen_core.first_run import commit_setup

    vault = _git_vault(tmp_path)
    write_user_profile(vault, profile="MULTI", clis=["claude"], machines="due")

    recorded, message = commit_setup(vault, [vault / "99-INDEX" / "USER-PROFILE.md"])

    assert recorded, message
    dirty = subprocess.run(["git", "-C", str(vault), "status", "--porcelain"],
                           capture_output=True, text=True, check=True, timeout=60)
    assert "USER-PROFILE.md" not in dirty.stdout


def test_it_records_only_what_it_wrote(tmp_path):
    """Il lavoro in corso di qualcun altro non è affare dell'installer."""
    import subprocess

    from nexgen_core.first_run import commit_setup

    vault = _git_vault(tmp_path)
    (vault / "04-NOW").mkdir(parents=True, exist_ok=True)
    mine = vault / "04-NOW" / "appunti-miei.md"
    mine.write_text("# in mezzo a una frase\n", encoding="utf-8")
    write_user_profile(vault, profile="MINIMAL", clis=["claude"], machines="una")

    commit_setup(vault, [vault / "99-INDEX" / "USER-PROFILE.md"])

    staged = subprocess.run(["git", "-C", str(vault), "show", "--name-only",
                             "--format=", "HEAD"],
                            capture_output=True, text=True, check=True, timeout=60)
    assert "USER-PROFILE.md" in staged.stdout
    assert "appunti-miei.md" not in staged.stdout, (
        "il lavoro in corso di qualcun altro è finito nel commit dell'installer"
    )


@pytest.mark.parametrize("trouble", ["no identity", "a signing key that does not work", "a signing key that waits"])
def test_nothing_stays_pending_when_git_cannot_name_or_sign_the_commit(tmp_path, monkeypatch, trouble):
    """Three files were left added and never saved, and every update after that refused to start."""
    import subprocess

    from nexgen_core import first_run

    vault = _git_vault(tmp_path)
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))

    def git(*args):
        return subprocess.run(["git", "-C", str(vault), *args], capture_output=True, text=True, encoding="utf-8", check=False, timeout=60).stdout

    for key in ("user.name", "user.email"):
        git("config", "--unset-all", key)
    git("config", "user.useConfigOnly", "true")
    if trouble != "no identity":
        git("config", "user.name", "Zoë")
        git("config", "user.email", "zoe@localhost")
        git("config", "commit.gpgsign", "true")
        git("config", "gpg.program", str(tmp_path / "no-such-gpg"))
    if trouble == "a signing key that waits":
        real = subprocess.run

        def waits(argv, **kwargs):
            if "commit" in argv and "commit.gpgsign=false" not in argv:
                (vault / ".git" / "index.lock").write_bytes(b"")  # what the stopped commit leaves
                raise subprocess.TimeoutExpired(argv, 60)
            return real(argv, **kwargs)

        monkeypatch.setattr(first_run.subprocess, "run", waits)
    write_user_profile(vault, profile="MINIMAL", clis=["claude"], machines="una")
    config = (vault / ".git" / "config").read_bytes()

    outcome, _message = first_run.commit_setup(vault, [vault / "99-INDEX" / "USER-PROFILE.md"])

    assert outcome == first_run.RECORDED
    assert "USER-PROFILE.md" not in git("status", "--porcelain")
    assert git("log", "-1", "--format=%an").strip() == ("NeXgen Engine" if trouble == "no identity" else "Zoë")
    assert (vault / ".git" / "config").read_bytes() == config


def test_a_remote_that_does_not_exist_yet_is_not_named(tmp_path):
    """Chi dice «2+ macchine» prima di avere un remoto privato non ha
    sbagliato niente, e non deve trovarsi l'allineamento bloccato."""
    vault = _git_vault(tmp_path)

    write_remotes(vault, profile="MULTI")

    text = (vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml").read_text(
        encoding="utf-8"
    )
    assert "authoritative_remote: local" in text


def test_a_remote_that_exists_is_the_one_that_gets_named(tmp_path):
    import subprocess

    vault = _git_vault(tmp_path)
    subprocess.run(["git", "-C", str(vault), "remote", "add", "origin",
                    "https://example.invalid/vault.git"], check=True,
                   capture_output=True, timeout=60)

    write_remotes(vault, profile="MULTI")

    text = (vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml").read_text(
        encoding="utf-8"
    )
    assert "authoritative_remote: origin" in text


def test_the_installer_writes_its_commands_inside_the_sandbox(tmp_path, monkeypatch):
    """La sandbox vale anche per i comandi installati.

    Onesto su cosa prova e cosa no: `install_shims` risolve la home da sé e
    già rispetta NEXGEN_HOME, quindi questo test passa anche togliendo il
    parametro esplicito da `install_launchers`. Resta perché fissa la
    proprietà — i comandi finiscono nella home data — non perché abbia
    trovato il guasto. Il guasto vero (i comandi di questa macchina riscritti
    verso una cartella in /tmp durante una prova, alle 10:30 del 21 agosto)
    non è stato riprodotto: nessuna delle esecuzioni sospette lo rifà.
    """
    from nexgen_core.bootstrap import install_launchers

    real = tmp_path / "macchina-vera" / ".local" / "bin"
    real.mkdir(parents=True)
    (real / "agent-sync").write_text("#!/bin/sh\n# il comando vero\n", encoding="utf-8")

    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox"))

    install_launchers(REPO_ROOT)

    assert (real / "agent-sync").read_text(encoding="utf-8") == "#!/bin/sh\n# il comando vero\n"
    ext = ".cmd" if sys.platform == "win32" else ""
    assert (tmp_path / "sandbox" / ".local" / "bin" / f"nexgen{ext}").is_file()


def _full_scaffold(tmp_path: Path) -> Path:
    """Un vault come lo vede l'installer: scaffold completo, niente domande."""
    vault = _vault(tmp_path)
    for name in ("01-NOTES", "02-PROJECTS", "04-NOW", "99-SECRETS"):
        (vault / name).mkdir(parents=True, exist_ok=True)
    (vault / "INIT.md").write_text("# INIT\n", encoding="utf-8")
    (vault / "00-START-HERE.md").write_text("# Start\n", encoding="utf-8")
    instructions = vault / "03-INFRA" / "agent-universal-layer" / "instructions"
    instructions.mkdir(parents=True, exist_ok=True)
    (instructions / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
    return vault


def test_init_local_is_the_no_conversation_install(tmp_path, monkeypatch, capsys):
    """`nexgen init --local`: una macchina, zero domande, zero segreti.

    Le risposte sono già decise (MINIMAL / LOCAL-ONLY) e il resto del
    percorso è lo stesso codice dell'installazione guidata: profilo scritto,
    remoto 'local', manifest seminato, allineamento eseguito, verdetto finale.
    """
    from nexgen_core import bootstrap

    vault = _full_scaffold(tmp_path)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox-home"))
    monkeypatch.setattr(bootstrap, "align_now", lambda timeout=900.0: (True, "ok"))
    monkeypatch.setattr(bootstrap, "remaining_problems", lambda: (0, []))

    exit_code = bootstrap.main(["--local", "--root", str(vault)])

    assert exit_code == 0
    capsys.readouterr()  # l'output dipende dalla lingua: si verificano i file

    profile = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "- **profile**: `MINIMAL`" in profile
    assert "- **sync_method**: `manual`" in profile

    remotes = (vault / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml").read_text(
        encoding="utf-8"
    )
    assert "authoritative_remote: local" in remotes

    assert (vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml").is_file()


def test_init_local_on_a_second_run_fills_nothing_again(tmp_path, monkeypatch, capsys):
    """Idempotente: alla seconda passata il profilo pieno resta intoccato."""
    from nexgen_core import bootstrap

    vault = _full_scaffold(tmp_path)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox-home"))
    monkeypatch.setattr(bootstrap, "align_now", lambda timeout=900.0: (True, "ok"))
    monkeypatch.setattr(bootstrap, "remaining_problems", lambda: (0, []))

    assert bootstrap.main(["--local", "--root", str(vault)]) == 0
    assert bootstrap.main(["--local", "--root", str(vault)]) == 0

    # il profilo pieno resta identico: nessuna sovrascrittura alla seconda passata
    profile = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "- **profile**: `MINIMAL`" in profile
    assert "[MINIMAL | MULTI]" not in profile


def test_render_writes_to_the_stdout_of_the_moment_not_the_one_at_import(monkeypatch, capsys):
    """Bound at import, the default stream was a closed capture once something replaced sys.stdout."""
    import io

    from nexgen_core import bootstrap

    replaced = io.StringIO()
    monkeypatch.setattr(sys, "stdout", replaced)
    bootstrap.render([bootstrap.Finding("python", True)], "Prerequisites")
    assert "python" in replaced.getvalue()


def test_a_folder_that_is_not_a_vault_yet_is_left_exactly_as_it_was(tmp_path, capsys):
    """Creating the folders first made the folder non-empty and blocked the `git clone` of the template it needs next."""
    from nexgen_core import bootstrap

    root = tmp_path / "KnowledgeVault"
    root.mkdir()
    findings = bootstrap.scaffold(root, write=True)
    assert list(root.iterdir()) == [], "nothing is created in a folder that lacks the template"
    remedies = " ".join(f.remedy for f in findings if not f.ok)
    assert bootstrap.TEMPLATE_URL in remedies and str(root) in remedies


def test_a_half_cloned_vault_keeps_the_old_message_and_is_still_not_written_to(tmp_path):
    from nexgen_core import bootstrap

    root = _full_scaffold(tmp_path)
    (root / "INIT.md").unlink()
    findings = bootstrap.scaffold(root, write=True)
    missing = [f for f in findings if not f.ok]
    assert [f.label for f in missing] == ["INIT.md"]
    from nexgen_core.i18n import t

    assert missing[0].remedy == t("the clone looks incomplete: double-check you cloned the whole repository")
    assert bootstrap.TEMPLATE_URL not in missing[0].remedy


def test_a_complete_vault_still_gets_its_missing_folders(tmp_path):
    from nexgen_core import bootstrap

    root = _full_scaffold(tmp_path)
    for leftover in (root / "04-NOW").glob("*"):
        leftover.unlink()
    (root / "04-NOW").rmdir()
    findings = bootstrap.scaffold(root, write=True)
    assert all(f.ok for f in findings)
    assert (root / "04-NOW").is_dir()


def test_render_survives_a_cp850_console():
    """Lo stdout non UTF-8 di Windows (codepage 850/1252 o output rediretto)
    non codifica i simboli del report: il render non deve mai sollevarsi."""
    import io

    from nexgen_core import bootstrap

    finding = bootstrap.Finding("git", False, required=True, remedy="install git")
    buf = io.BytesIO()
    stream = io.TextIOWrapper(buf, encoding="cp850")
    assert bootstrap.render([finding], "Prerequisites", stream=stream) == 1
    stream.flush()
    assert "[X]" in buf.getvalue().decode("cp850")


def test_init_problem_lines_survive_a_cp850_console(tmp_path, monkeypatch):
    """Le righe dei problemi passano dal template vero e dalla stampa vera di init:
    devono reggere cp850 sia la freccia del template sia la lineetta del messaggio."""
    import io
    from types import SimpleNamespace

    from nexgen_core import bootstrap
    from nexgen_core.report import CheckOutcome, Severity

    vault = _full_scaffold(tmp_path)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "sandbox-home"))
    monkeypatch.setattr(bootstrap, "align_now", lambda timeout=900.0: (True, "ok"))
    broken = CheckOutcome(id="prova", severity=Severity.BROKEN,
                          message="config mancante — da sistemare", action="ripara ora")
    fake = SimpleNamespace(broken=[broken])
    monkeypatch.setattr("nexgen_core.doctor.Doctor",
                        lambda: SimpleNamespace(run_diagnostics=lambda **k: fake))
    buf = io.BytesIO()
    out = io.TextIOWrapper(buf, encoding="cp850")
    monkeypatch.setattr(sys, "stdout", out)

    assert bootstrap.main(["--local", "--root", str(vault)]) == 1
    out.flush()
    assert "->" in buf.getvalue().decode("cp850")


def test_a_new_profile_names_only_commands_that_exist_today(tmp_path):
    vault = _vault(tmp_path)
    write_user_profile(vault, profile="MULTI", clis=["claude", "codex"], machines="two")

    text = (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")

    assert "- **sync_method**: `nexgen sync`" in text
    assert "agent-sync" not in text and "agent-doctor" not in text
