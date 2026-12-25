"""An update never loses, changes or refuses what a person wrote, whatever happens to it.

Each case starts from a folder with a person's work in it (saved in the history or not, names with spaces and
accents, bytes that are not text), runs the real updater, and compares that work byte by byte before and after:
when the update ends well, when it fails and goes back, and when it is killed in the middle of any step.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest
from nexgen_core import updater_lock
from test_nexgen_update_command import _env, _git, _load_updater, _split_vault, _upgrade_fixture
from test_nexgen_update_interrupted import _fixture, _run_until_it_hangs_at

SAVED = "01-NOTES/perché no, già salvata.md"
UNSAVED = {
    "01-NOTES/riunione di lunedì.md": "Però è così.\r\nseconda riga\n".encode(),
    "01-NOTES/città à la carte/foto è.bin": bytes(range(256)) * 9,
    "99-INDEX/le mie impostazioni.yaml": "tema: scuro\n".encode(),
}
#: git's words, never a person's: no line of the output may ask for them.
GIT_WORDS = re.compile(r"\bgit (?!merge --)|\bcommit(?:s|ted)?\b|\bstash\b|reset --hard|\brebase\b", re.IGNORECASE)


def _write(root: Path, name: str, content: bytes) -> None:
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(content)


def _save(root: Path, *names: str, message: str = "a note") -> str:
    _git(root, "add", "--", *names)
    _git(root, "commit", "-q", "-m", message)
    return _git(root, "rev-parse", "HEAD").stdout.strip()


def _persons_work(root: Path) -> None:
    """A saved note, the same note changed since and not saved, and files nobody saved."""
    _write(root, SAVED, "prima versione\n".encode())
    _save(root, SAVED, message="nota salvata")
    _write(root, SAVED, "seconda versione, non salvata\r\n".encode())
    for name, content in UNSAVED.items():
        _write(root, name, content)


def _bytes(root: Path) -> dict[str, str]:
    """Every file of the person, by name, with its digest."""
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for top in ("01-NOTES", "99-INDEX") for path in sorted((root / top).rglob("*"))
        if path.is_file() and path.name != "ENGINE-PIN.txt"
    }


def _in_history(repo: Path, name: str) -> str:
    return _git(repo, "-c", "core.quotePath=false", "log", "--format=%s", "--", name).stdout


def _run(updater, engine: Path, data: Path | None = None, *more: str) -> int:
    return updater.main(["--yes", "--allow-unverified", *more], environ={**_env(engine, data), "NEXGEN_DISABLE_HOST_MUTATIONS": "1"})


def _fail(updater, monkeypatch, verb: str, *, before=lambda: None) -> None:
    """The first `verb` of the new version fails, after `before` has run."""
    real, failed = updater._run, []

    def run(args, **kwargs):
        if args[-1] == verb and not failed:
            failed.append(1)
            before()
            return subprocess.CompletedProcess(args, 1, "", "synthetic failure")
        return real(args, **kwargs)

    monkeypatch.setattr(updater, "_run", run)


# -- work that is not saved -------------------------------------------------------------------------------------


@pytest.mark.parametrize("topology", ["one folder", "engine and vault"])
def test_unsaved_notes_do_not_stop_the_update_and_stay_byte_by_byte(tmp_path, monkeypatch, topology):
    updater = _load_updater()
    monkeypatch.setenv("FIXTURE_MARKER_DIR", str(tmp_path))
    _origin, engine = _fixture(tmp_path)
    data = _split_vault(tmp_path, engine) if topology == "engine and vault" else None
    _persons_work(data or engine)
    _write(engine, "01-NOTES/accanto al motore è.md", b"mine too\n")
    before = _bytes(data or engine), _bytes(engine)

    assert _run(updater, engine, data) == 0

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (_bytes(data or engine), _bytes(engine)) == before


def test_files_the_installer_staged_do_not_stop_the_update(tmp_path):
    """What an install without a Git identity leaves behind: files added to the index and never committed."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _write(engine, "local.md", b"saved\n")
    _save(engine, "local.md")
    _write(engine, "99-INDEX/USER-PROFILE.md", "nome: Zoë\n".encode())
    _git(engine, "add", "--", "99-INDEX/USER-PROFILE.md")

    assert _run(updater, engine) == 0

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (engine / "99-INDEX/USER-PROFILE.md").read_bytes() == "nome: Zoë\n".encode()


@pytest.mark.parametrize("verb", ["apply", "--summary"])
def test_an_update_that_fails_leaves_unsaved_work_byte_by_byte(tmp_path, monkeypatch, verb):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _persons_work(engine)
    before = _bytes(engine)
    if verb == "apply":
        _fail(updater, monkeypatch, verb)
    else:
        results = iter(((0, 0), (1, 1)))
        monkeypatch.setattr(updater, "_doctor", lambda *_a, **_k: next(results))

    assert _run(updater, engine) == 1

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert _bytes(engine) == before
    assert "nota salvata" in _in_history(engine, SAVED)


@pytest.mark.parametrize("saved", [False, True])
def test_a_changed_engine_file_stops_it_names_the_file_and_says_what_to_do(tmp_path, capsys, saved):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    mine = "le mie modifiche, però\n".encode()
    _write(engine, "CHANGELOG.md", mine)
    if saved:
        _save(engine, "CHANGELOG.md")
    head = _git(engine, "rev-parse", "HEAD").stdout

    assert _run(updater, engine) == 1

    error = capsys.readouterr().err
    assert "CHANGELOG.md" in error and "Move" in error and "nexgen update --yes" in error
    assert not GIT_WORDS.search(error), error
    assert (engine / "CHANGELOG.md").read_bytes() == mine
    assert _git(engine, "rev-parse", "HEAD").stdout == head
    # The sentence is true: once the copy is out of the folder, the same command goes through.
    (engine / "CHANGELOG.md").rename(tmp_path / "my copy.md")
    assert _run(updater, engine) == 0
    assert "Release 0.2.0." in (engine / "CHANGELOG.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("ignored", [False, True])
def test_a_file_the_new_version_would_put_on_top_of_a_persons_one_stops_it(tmp_path, capsys, ignored):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    _write(origin, "03-INFRA/novità.md", b"the engine's\n")
    _save(origin, "03-INFRA/novità.md")
    _git(origin, "tag", "-f", "v0.2.0")
    _write(engine, "03-INFRA/novità.md", b"the person's\n")
    if ignored:
        (engine / ".git" / "info" / "exclude").write_text("*.md\n", encoding="utf-8")

    assert _run(updater, engine) == 1

    assert "03-INFRA/novità.md" in capsys.readouterr().err
    assert (engine / "03-INFRA/novità.md").read_bytes() == b"the person's\n"


# -- work saved while an update was under way ---------------------------------------------------------------------


@pytest.mark.parametrize("topology", ["one folder", "engine and vault"])
def test_going_back_keeps_the_notes_saved_and_written_meanwhile(tmp_path, monkeypatch, capsys, topology):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    data = _split_vault(tmp_path, engine) if topology == "engine and vault" else None
    if data is None:
        _persons_work(engine)
    old = _git(engine, "rev-parse", "HEAD").stdout.strip()
    late = {"01-NOTES/arrivata dopo è.md": b"saved meanwhile\r\n", "01-NOTES/arrivata dopo, non salvata.md": b"\x00\xff"}

    def someone_writes():
        for name, content in late.items():
            _write(engine, name, content)
        _save(engine, "01-NOTES/arrivata dopo è.md", message="una nota durante l'aggiornamento")

    _fail(updater, monkeypatch, "apply", before=someone_writes)
    before = _bytes(engine) if data is None else {}

    assert _run(updater, engine, data) == 1

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    after = _bytes(engine)
    assert {name: after[name] for name in before} == before
    assert {name: (engine / name).read_bytes() for name in late} == late
    assert "una nota durante l'aggiornamento" in _in_history(engine, "01-NOTES/arrivata dopo è.md")
    assert _git(engine, "merge-base", "--is-ancestor", old, "HEAD").returncode == 0
    assert "Rolled back to v0.1.0" in capsys.readouterr().err
    # And the update can be tried again, with everything still there.
    now = _bytes(engine)
    if data is None:
        assert _run(updater, engine) == 0
        assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
        assert _bytes(engine) == now


def test_going_back_keeps_an_engine_file_the_person_changed_meanwhile(tmp_path, monkeypatch):
    """The one file both sides want: the person's bytes win, saved or not, and are never dropped."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _fail(updater, monkeypatch, "apply", before=lambda: _write(engine, "CHANGELOG.md", "tutto mio, è\n".encode()))

    assert _run(updater, engine) == 1

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert (engine / "CHANGELOG.md").read_bytes() == "tutto mio, è\n".encode()


def test_going_back_keeps_a_saved_change_to_an_engine_file(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    def saved_meanwhile():
        _write(engine, "CHANGELOG.md", b"all mine\n")
        _write(engine, SAVED, b"and a note\n")
        _save(engine, "CHANGELOG.md", SAVED, message="mine")

    _fail(updater, monkeypatch, "apply", before=saved_meanwhile)

    assert _run(updater, engine) == 1

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert (engine / "CHANGELOG.md").read_bytes() == b"all mine\n"
    assert (engine / SAVED).read_bytes() == b"and a note\n"
    assert "mine" in _in_history(engine, SAVED)


# -- killed in the middle -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("after_the_kill", ["nothing", "a saved note", "an unsaved note"])
@pytest.mark.parametrize("step", ["doctor-before", "merge", "pin", "apply", "doctor-after"])
def test_killed_in_any_step_the_same_command_finishes_and_no_note_is_lost(tmp_path, monkeypatch, capsys, step, after_the_kill):
    from nexgen_core import i18n

    monkeypatch.setattr(i18n, "_language", "en")
    updater = _load_updater()
    _origin, engine = _fixture(tmp_path)
    marker = tmp_path / "marker"
    marker.mkdir()
    data = _split_vault(tmp_path, engine) if step == "pin" else None
    home = data or engine
    _persons_work(home)
    before = _bytes(home)

    _run_until_it_hangs_at(step, engine, marker, data)

    assert _bytes(home) == before, "the killed update touched the person's files"
    late = "01-NOTES/dopo l'interruzione, però.md"
    if after_the_kill != "nothing":
        _write(home, late, "arrivata dopo\r\n".encode())
        before = _bytes(home)
    if after_the_kill == "a saved note":
        _save(home, late, message="nota dopo l'interruzione")

    monkeypatch.setenv("FIXTURE_MARKER_DIR", str(marker))
    monkeypatch.delenv("FIXTURE_STALL", raising=False)
    capsys.readouterr()
    assert _run(updater, engine, data) == 0

    said = capsys.readouterr()
    assert "reset --hard" not in said.out + said.err
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (marker / "applied").read_text(encoding="utf-8").split()[-1] == "0.2.0"
    assert _bytes(home) == before
    if after_the_kill == "a saved note":
        assert "nota dopo l'interruzione" in _in_history(home, late)
    assert "nota salvata" in _in_history(home, SAVED)
    assert not (engine.parent / "state" / "nexgen-update.journal.json").exists()


def _cut_while_moving(tmp_path: Path, *, journal: dict) -> Path:
    """The folder as a git killed while it was writing files leaves it."""
    origin, engine = _upgrade_fixture(tmp_path)
    added = ("03-INFRA/uno è.md", "03-INFRA/due.md", "03-INFRA/tre.md")
    for name in added:
        _write(origin, name, f"{name}: a file only the new version has\n".encode() * 40)
    _save(origin, *added, message="more files")
    _git(origin, "tag", "-f", "v0.2.0")
    _persons_work(engine)
    old = _git(engine, "rev-parse", "HEAD").stdout.strip()
    _git(engine, "fetch", "-q", "origin", "refs/tags/v0.2.0:refs/tags/v0.2.0")
    new = _git(engine, "rev-parse", "v0.2.0").stdout.strip()
    _write(engine, added[0], (origin / added[0]).read_bytes())  # written whole
    _write(engine, added[1], (origin / added[1]).read_bytes()[:70])  # killed while writing this one
    for name in ("CHANGELOG.md", "VERSION"):
        (engine / name).unlink()  # git takes the old one away first
    state = engine.parent / "state"
    state.mkdir()
    updater_lock.write_journal(state, **{
        "previous_head": old, "previous_label": "v0.1.0", "target_ref": "v0.2.0", "target_rev": new, "target_label": "v0.2.0",
        "target_version": "0.2.0", "target_channel": "stable", "release": True, "pin_file": None, "step": "merge",
        **{key: {"old": old, "new": new}[value] for key, value in journal.items()},
    })
    (engine / ".git" / "index.lock").write_bytes(b"")
    return engine


@pytest.mark.parametrize("journal", [{}, {"moving_from": "old", "moving_to": "new"}], ids=["written by 4.2.0", "written now"])
def test_a_folder_cut_while_git_was_writing_it_is_completed(tmp_path, journal):
    updater = _load_updater()
    engine = _cut_while_moving(tmp_path, journal=journal)
    _write(engine, "01-NOTES/dopo il taglio è.md", b"late\n")
    before = _bytes(engine)

    assert _run(updater, engine) == 0

    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert (engine / "03-INFRA/due.md").read_text(encoding="utf-8").count("\n") == 40
    assert _bytes(engine) == before
    assert "nota salvata" in _in_history(engine, SAVED)
    changed = _git(engine, "-c", "core.quotePath=false", "status", "--porcelain", "--untracked-files=all").stdout
    assert "03-INFRA" not in changed and "VERSION" not in changed and "CHANGELOG" not in changed


def test_a_file_the_person_wrote_on_a_half_moved_folder_is_kept(tmp_path, capsys):
    updater = _load_updater()
    engine = _cut_while_moving(tmp_path, journal={})
    _write(engine, "03-INFRA/due.md", "riscritto da me, è mio\n".encode())
    _write(engine, "CHANGELOG.md", "anche questo è mio\n".encode())

    assert _run(updater, engine) == 1  # both sides want them now: it stops and names them

    error = capsys.readouterr().err
    assert "03-INFRA/due.md" in error and "CHANGELOG.md" in error
    assert (engine / "03-INFRA/due.md").read_bytes() == "riscritto da me, è mio\n".encode()
    assert (engine / "CHANGELOG.md").read_bytes() == "anche questo è mio\n".encode()
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"


@pytest.mark.parametrize("moment", ["before the folder moves", "after the folder moved"])
@pytest.mark.parametrize("late", ["saved", "unsaved"])
def test_a_way_back_that_is_killed_is_finished_by_the_same_command(tmp_path, monkeypatch, capsys, late, moment):
    """The new version failed, the engine was going back, and the machine went off."""
    from nexgen_core import updater_tree

    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _persons_work(engine)

    class PowerCut(BaseException):
        pass

    def meanwhile():
        _write(engine, "CHANGELOG.md", "scritto durante, è mio\n".encode())
        _write(engine, "01-NOTES/durante è.md", b"meanwhile\n")
        if late == "saved":
            _save(engine, "CHANGELOG.md", "01-NOTES/durante è.md", message="durante")
        monkeypatch.setattr(updater, "_git", cut)

    real, settle, dead = updater._git, updater_tree.settle, []

    def cut(repo, *args, **kwargs):
        if args[:2] == ("reset", "--keep"):
            if moment == "after the folder moved":
                real(repo, *args, **kwargs)
            dead.append(1)
            raise PowerCut
        return real(repo, *args, **kwargs)

    # What a dead process would not do any more: its own clean-up.
    monkeypatch.setattr(updater_tree, "settle", lambda *args: None if dead else settle(*args))
    _fail(updater, monkeypatch, "apply", before=meanwhile)
    with pytest.raises(PowerCut):
        _run(updater, engine)
    monkeypatch.setattr(updater_tree, "settle", settle)
    monkeypatch.setattr(updater, "_git", real)
    capsys.readouterr()

    code = _run(updater, engine)

    # The engine is whole, and it stops only because the person changed a file of the new version.
    assert (code, (engine / "VERSION").read_text(encoding="utf-8").strip()) in ((0, "0.2.0"), (1, "0.1.0"))
    assert (engine / "CHANGELOG.md").read_bytes() == "scritto durante, è mio\n".encode()
    assert (engine / "01-NOTES/durante è.md").read_bytes() == b"meanwhile\n"
    assert (engine / SAVED).read_bytes() == "seconda versione, non salvata\r\n".encode()
    if code:
        assert "CHANGELOG.md" in capsys.readouterr().err
        (engine / "CHANGELOG.md").rename(tmp_path / "mine.md")
        assert _run(updater, engine) == 0


def test_no_message_of_an_update_offers_a_command_that_drops_work(tmp_path, monkeypatch, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    assert _run(updater, engine, None, "--json") == 0

    said = capsys.readouterr()
    assert "reset --hard" not in said.out + said.err
    answer = json.loads(said.out)
    assert answer["updated"] is True and answer["previous_commit"]
