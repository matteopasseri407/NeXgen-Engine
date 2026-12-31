"""`nexgen vault dream`: what it collects, what it refuses, and what it writes.

No model is ever started: every pass injects a function that answers with a
JSON string. No test touches the real Vault or the real bots: each one builds a
git repository and a home under tmp_path.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, help_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.dreaming import check_dreaming  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault import audit, dream, dream_diary, dream_sources, gate, proposals  # noqa: E402
from nexgen_core.vault.dream_config import DreamConfig, DreamConfigError, load  # noqa: E402
from nexgen_core.vault.dream_ops import plan  # noqa: E402
from nexgen_core.vault.dream_sources import DreamState, collect, digest  # noqa: E402

NOW = datetime.now(UTC)


# --- helpers -----------------------------------------------------------


@pytest.fixture(autouse=True)
def one_clock(monkeypatch):
    """One hour for the whole test: `check` asks the clock itself, and a suite that crosses midnight UTC would
    hand it another day than the `NOW` the passes before it ran with."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    for module in (dream, dream_sources):
        monkeypatch.setattr(module, "datetime", Frozen)


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
                            timeout=30, **no_window_kwargs())
    return result.stdout


def init_bare(path: Path) -> Path:
    """An empty git repository shaped like a Vault."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True, capture_output=True,
                   timeout=30, **no_window_kwargs())
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "Test")
    (path / "01-NOTES").mkdir()
    return path


def init_repo(path: Path) -> Path:
    """A Vault-shaped git repository with one note."""
    init_bare(path)
    (path / "01-NOTES" / "seed.md").write_text("# Seed\n\nA note.\n", encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "seed")
    return path


def commit_file(repo: Path, rel: str, content: str, message: str = "add") -> None:
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(repo, "add", rel)
    _git(repo, "commit", "-q", "-m", message)


def commits(repo: Path) -> int:
    return int(_git(repo, "rev-list", "--count", "HEAD").strip())


def memory(home: Path, rows: list[str], bot: str = "alpha") -> Path:
    path = home / ".orca" / "bots" / bot / "MEMORY.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    (path.parent / "bot.json").write_text('{"name":"' + bot + '"}\n', encoding="utf-8")
    (path.parent / "SOUL.md").write_text("# Test bot\n", encoding="utf-8")
    body = "# Memory\n\n" + "\n".join(f"- {row}" for row in rows) + "\n"
    path.write_text(body, encoding="utf-8")
    return path


def config(**extra) -> DreamConfig:
    values = {"archive_root": "99-ARCHIVE", "promote_folder": "01-NOTES",
              "model_command": (sys.executable,)}
    values.update(extra)
    return DreamConfig(**values)


def collected_now(vault: Path, home: Path, cfg: DreamConfig):
    return collect(vault, home, cfg, DreamState(), now=NOW)


def note_ref(collected, rel: str) -> str:
    return next(note.ref for note in collected.notes if note.rel == rel)


def row_ref(collected, start: str) -> str:
    return next(item.ref for item in collected.rows if item.text.startswith(start))


def apply_reply(vault: Path, home: Path, state: Path, cfg: DreamConfig, reply: object) -> int:
    yes = [{"confirm": True}]
    return dream.run(vault=vault, home=home, base_state=state, config=cfg,
                    ask=lambda prompt: json.dumps(reply if "Vault notes (changed" in prompt else yes),
                    now=NOW, output=lambda _line: None)


# --- check without a model ---------------------------------------------


def test_check_says_nothing_to_do_without_any_memory(tmp_path):
    vault = init_bare(tmp_path / "vault")
    home = tmp_path / "home"
    home.mkdir()
    state = tmp_path / "state"

    assert dream.check(vault=vault, home=home, base_state=state, config=config(), output=lambda _l: None) == 1
    assert not (state / "state.json").exists()


def test_check_sees_a_new_bot_row(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact worth saving"])

    assert dream.check(vault=vault, home=home, base_state=tmp_path / "state", config=config(),
                      output=lambda _l: None) == 0


def test_identical_rows_become_one_candidate_with_both_authors_and_are_seen(tmp_path):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    fact = "The handoff is documented."
    memory(home, [fact, fact])
    memory(home, [fact], bot="beta")
    cfg = config()
    collected = collected_now(vault, home, cfg)
    assert len(collected.rows) == 1
    assert collected.rows[0].authors == ("alpha", "beta")
    assert "- m1 (alpha, beta): The handoff is documented." in dream.build_prompt(collected, cfg)
    assert apply_reply(vault, home, state, cfg, []) == 0
    assert dream_diary.read(state)["operations"] == []
    snapshot = dream.load_state(state / dream.STATE_FILE)
    assert snapshot.rows == {"alpha/MEMORY.md": [digest(fact)], "beta/MEMORY.md": [digest(fact)]}
    assert collect(vault, home, cfg, snapshot, now=NOW).rows == []


def test_obsolete_promotion_setting_is_ignored(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    bot_dir = memory(home, ["One fact."]).parent
    (bot_dir / "memory").mkdir()
    (bot_dir / "memory" / "topic.md").write_text("# A topic\n", encoding="utf-8")
    override = tmp_path / "dream.yaml"
    override.write_text("promote:\n  min_bots: 0\n", encoding="utf-8")
    cfg = load(vault, str(override))
    assert {item.kind for item in collected_now(vault, home, cfg).rows} == {"row", "note"}
    assert cfg.max_rows == 20


def test_saved_append_refuses_a_changed_fingerprint(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    memory(home, ["The handoff is documented."])
    cfg = config()
    reply = [{"op": "append", "ref": "m1", "target": "v1", "text": "Handoff is ready.", "why": "Update status."}]
    assert apply_reply(vault, home, state, cfg, reply) == 0
    report = dream_diary.read(state)
    assert report["operations"][0]["why"] == "Update status."
    commit_file(vault, "01-NOTES/seed.md", "# Seed\n\nEdited after the proposal.\n")
    before = commits(vault)
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    assert dream.run(vault=vault, home=home, base_state=state, config=cfg, proposal=report["proposal"]) == 1
    assert dream_diary.read(state)["operations"][0]["reason"] == "01-NOTES/seed.md changed after the proposal."
    assert commits(vault) == before
    assert (vault / "01-NOTES/seed.md").read_text(encoding="utf-8").endswith("Edited after the proposal.\n")


def test_check_clears_reported_memory_after_a_proposal(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / "state"
    cfg = config()

    assert apply_reply(vault, home, state, cfg, []) == 0
    assert dream.check(vault=vault, home=home, base_state=state, config=cfg, output=lambda _l: None) == 1
    (home / ".orca" / "bots" / "alpha" / "MEMORY.md").write_text("- a fact\n- another fact\n", encoding="utf-8")
    assert dream.check(vault=vault, home=home, base_state=state, config=cfg, output=lambda _l: None) == 0


# --- collection and exclusions -----------------------------------------


def test_collect_numbers_rows_and_notes_and_finds_broken_links(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    memory(home, ["first fact", "second fact"])

    collected = collected_now(vault, home, config())

    assert [item.ref for item in collected.rows] == ["m1", "m2"]
    assert all(note.ref.startswith("v") for note in collected.notes)
    assert any(entry["source"] == "01-NOTES/linker.md" for entry in collected.broken)


def test_secret_folder_and_sensitive_tag_are_never_collected(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "99-SECRETS/keys.md", "# Keys\n\nsecret\n")
    commit_file(vault, "01-NOTES/money.md", "---\ntags:\n  - finance\n---\n\n# Money\n\nnumbers\n")
    commit_file(vault, "99-INDEX/catalog.md", "# Private index\n")
    commit_file(vault, "03-INFRA/agent-universal-layer/role.md", "# Configuration\n")
    commit_file(vault, "01-NOTES/open.md", "# Open\n\nordinary\n")
    home = tmp_path / "home"
    home.mkdir()

    rels = {note.rel for note in collected_now(vault, home, config()).notes}

    assert "01-NOTES/open.md" in rels
    assert "99-SECRETS/keys.md" not in rels
    assert "01-NOTES/money.md" not in rels
    assert "99-INDEX/catalog.md" not in rels
    assert "03-INFRA/agent-universal-layer/role.md" not in rels


def test_excluded_bot_and_tagged_row_are_skipped(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["ordinary fact", "a finance fact #finance"])
    memory(home, ["hidden fact"], bot="private")

    collected = collected_now(vault, home, config(exclude_bots=("private",)))

    texts = [item.text for item in collected.rows]
    assert texts == ["ordinary fact"]


def test_unidentified_bot_and_sensitive_memory_folder_are_skipped(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["ordinary fact"])
    bot_dir = home / ".orca" / "bots" / "alpha"
    sensitive = bot_dir / "memory" / "finance" / "account.md"
    sensitive.parent.mkdir(parents=True)
    sensitive.write_text("# Finance\nSensitive topic\n", encoding="utf-8")
    orphan = home / ".orca" / "bots" / "orphan"
    orphan.mkdir()
    (orphan / "MEMORY.md").write_text("- unrelated folder\n", encoding="utf-8")

    collected = collected_now(vault, home, config())

    assert [item.text for item in collected.rows] == ["ordinary fact"]
    assert not any(item.text == "Finance" for item in collected.rows)


def test_a_seen_row_is_not_collected_twice(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    first = collected_now(vault, home, cfg)
    stamp = NOW.strftime("%Y%m%d-%H%M%S")
    state = DreamState(last_run=stamp, rows=first.row_snapshot, notes=first.note_snapshot,
                       shown={note.rel: stamp for note in first.notes}, memory_files=first.memory_snapshot)

    second = collect(vault, home, cfg, state, now=NOW)

    assert not second.rows and not second.notes


# --- operations --------------------------------------------------------


def test_every_valid_operation_is_planned_without_writing(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/a.md", "# Alpha\n\nalpha body\n")
    commit_file(vault, "01-NOTES/b.md", "# Beta\n\nbeta body\n")
    commit_file(vault, "02-PROJECTS/finished.md", "# Finished\n\ndone\n")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    memory(home, [f"fact {index}" for index in range(5)])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    refs = {note.rel: note.ref for note in collected.notes}
    entries = [
        {"op": "promuovi", "ref": row_ref(collected, "fact 0"), "title": "Durable fact"},
        {"op": "unisci", "source": refs["01-NOTES/a.md"], "target": refs["01-NOTES/b.md"]},
        {"op": "archivia", "ref": refs["02-PROJECTS/finished.md"]},
        {"op": "collega", "ref": refs["01-NOTES/linker.md"], "old": "[[gone]]", "new": "[[01-NOTES/seed.md]]"},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["valid"] * 4
    assert [operation.kind for operation in operations] == ["promuovi", "unisci", "archivia", "collega"]
    assert (vault / "01-NOTES/a.md").is_file()
    assert "[[gone]]" in (vault / "01-NOTES/linker.md").read_text(encoding="utf-8")


def test_invalid_operations_are_refused_without_writing(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/taken.md", "# Taken\n\nalready here\n")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    refs = {note.rel: note.ref for note in collected.notes}
    entries = [
        {"op": "unknown", "ref": "v1"},
        {"op": "promuovi", "ref": "m1", "title": "Taken"},
        {"op": "unisci", "source": refs["01-NOTES/linker.md"], "target": refs["01-NOTES/linker.md"]},
        {"op": "archivia", "ref": "missing"},
        {"op": "collega", "ref": refs["01-NOTES/linker.md"], "old": "[[gone]]", "new": "[[not here]]"},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["invalid"] * 5
    assert (vault / "01-NOTES/taken.md").is_file()
    assert "a fact" in (home / ".orca" / "bots" / "alpha" / "MEMORY.md").read_text(encoding="utf-8")

def test_plan_refuses_bot_memory_targets_and_paths_outside_the_vault(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    memory(home, ["a fact"])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    refs = {note.rel: note.ref for note in collected.notes}
    entries = [
        {"op": "aggiungi", "ref": "m1", "target": "zephyr/MEMORY.md", "text": "A new fact."},
        {"op": "aggiungi", "ref": "m1", "target": "~/.orca/bots/zephyr/memory/topic.md", "text": "A new fact."},
        {"op": "aggiungi", "ref": "m1", "target": "../outside/note.md", "text": "A new fact."},
        {"op": "aggiungi", "ref": "m1", "target": "C:/" + "Users/someone/notes.md", "text": "A new fact."},
        {"op": "collega", "ref": refs["01-NOTES/linker.md"], "old": "[[gone]]",
         "new": "[[~/.orca/bots/zephyr/MEMORY.md]]"},
        {"op": "aggiungi", "ref": "m1", "target": "zephyr/notes.md", "text": "A new fact."},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    reasons = [operation.reason.lower() for operation in operations]
    assert [operation.status for operation in operations] == ["invalid"] * len(entries)
    assert "private memory" in reasons[0] and "private memory" in reasons[1]
    assert "outside the vault" in reasons[2] and "outside the vault" in reasons[3]
    assert "private memory" in reasons[4]
    assert "not shown" in reasons[5]


def test_target_filter_accepts_vault_folders_named_bots_or_memory(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    entries = [
        {"op": "aggiungi", "ref": "m1", "target": "02-PROJECTS/bots/kurisu.md", "text": "A new fact."},
        {"op": "aggiungi", "ref": "m1", "target": "03-INFRA/memory/note.md", "text": "A new fact."},
        {"op": "aggiungi", "ref": "m1", "target": "zephyr/memory/topic.md", "text": "A new fact."},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["invalid", "invalid", "invalid"]
    assert all("not shown" in operation.reason.lower() for operation in operations)


def test_content_pointer_filter_requires_a_memory_path_suffix_or_few_words(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    memory(home, ["row one", "row two", "row three", "row four", "row five"])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    entries = [
        {"op": "promuovi", "ref": "m1", "title": "Squadra di bot",
         "text": "Squadra di bot (carattere e strumenti, ritiro di un bot): memory/squadra-bot.md"},
        {"op": "promuovi", "ref": "m2", "title": "Dettagli flotta",
         "text": "Dettagli in `memory/flotta.md`."},
        {"op": "promuovi", "ref": "m3", "title": "Dreaming legge",
         "text": "Dreaming legge MEMORY.md dei bot in sola lettura"},
        {"op": "promuovi", "ref": "m4", "title": "Riordino notturno",
         "text": "Il riordino notturno legge memory/journal.md e poi scrive il diario nel Vault"},
        {"op": "promuovi", "ref": "m5", "title": "Percorso breve",
         "text": "Vedi memory/flotta.md qui."},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["invalid", "invalid", "valid", "valid", "invalid"]
    assert "private memory" in operations[0].reason.lower()
    assert "private memory" in operations[1].reason.lower()
    assert "private memory" in operations[4].reason.lower()


def test_plan_refuses_a_duplicate_append_with_normalized_text(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    commit_file(vault, "01-NOTES/maintenance.md",
                "# Maintenance\n\nThe kiln PID\ncontroller uses a thermocouple.\n")
    memory(home, ["The kiln PID controller uses a thermocouple."])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    target = note_ref(collected, "01-NOTES/maintenance.md")
    entries = [
        {"op": "aggiungi", "ref": "m1", "target": target,
         "text": "  the KILN pid controller uses a thermocouple!  "},
        {"op": "aggiungi", "ref": "m1", "target": target,
         "text": "The kiln needs a new gasket."},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["invalid", "valid"]
    assert "already" in operations[0].reason.lower()


def test_plan_refuses_duplicate_by_shared_content_words_and_numbers(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    commit_file(vault, "01-NOTES/kiln.md",
                "# Kiln\n\nIl telaio del pannello misura 1366 × 608 mm.\n\n"
                "Il portello si chiude verso sinistra.\n")
    memory(home, ["row one", "row two", "row three", "row four"])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    target = note_ref(collected, "01-NOTES/kiln.md")
    entries = [
        {"op": "aggiungi", "ref": "m1", "target": target, "text": "Telaio 1366 × 608."},
        {"op": "aggiungi", "ref": "m2", "target": target, "text": "Telaio 1366 × 609."},
        {"op": "aggiungi", "ref": "m3", "target": target, "text": "Il portello si chiude verso destra."},
        {"op": "aggiungi", "ref": "m4", "target": target, "text": "Telaio pannello."},
    ]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [operation.status for operation in operations] == ["invalid", "valid", "valid", "valid"]
    assert "already" in operations[0].reason.lower()


def test_duplicate_reason_is_written_to_the_diary(tmp_path):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    commit_file(vault, "01-NOTES/maintenance.md", "# Maintenance\n\nThe kiln needs a new gasket.\n")
    memory(home, ["The kiln needs a new gasket."])
    reply = [{"op": "aggiungi", "ref": "m1", "target": "v1",
              "text": "The kiln needs a new gasket."}]

    assert apply_reply(vault, home, state, config(), reply) == 0

    report = dream_diary.read(state)
    assert report["operations"][0]["status"] == "invalid"
    assert "already" in report["operations"][0]["reason"].lower()
    lines = []
    dream_diary.show(report, lines.append)
    assert any("Refused" in line and "already" in line.lower() for line in lines)


def test_refused_target_reason_is_in_the_diary(tmp_path):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    memory(home, ["a fact"])
    reply = [{"op": "aggiungi", "ref": "m1", "target": "zephyr/MEMORY.md", "text": "A new fact."}]

    assert apply_reply(vault, home, state, config(), reply) == 0

    report = dream_diary.read(state)
    assert report["operations"][0]["status"] == "invalid"
    assert "private memory" in report["operations"][0]["reason"].lower()
    lines = []
    dream_diary.show(report, lines.append)
    assert any("Refused" in line and "private memory" in line.lower() for line in lines)


def test_new_dreaming_messages_have_italian_translations():
    from nexgen_core import i18n

    i18n.set_language("it")
    try:
        assert i18n.t("the usage limit was reached") == "il limite d'uso è stato raggiunto"
        assert i18n.t("The target is a bot's private memory file.") == \
            "Il bersaglio è un file privato della memoria di un bot."
        assert i18n.t("The target path is outside the Vault.") == \
            "Il percorso del bersaglio è fuori dal Vault."
        assert i18n.t("This fact only points to a bot's private memory file.") == \
            "Questo fatto è solo un rimando a un file privato della memoria di un bot."
        assert i18n.t("The target note could not be read.") == \
            "Non è stato possibile leggere la nota di destinazione."
        assert i18n.t("This fact is already in the target note.") == \
            "Questo fatto è già presente nella nota di destinazione."
    finally:
        i18n.set_language(None)


def test_promote_plan_points_at_a_new_vault_note_without_removing_the_row(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    path = memory(home, [f"fact {index}" for index in range(5)])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = row_ref(collected, "fact 0")

    operation = plan([{"op": "promuovi", "ref": ref, "title": "Durable"}], collected, vault, cfg, "2026-12-11")[0]

    assert operation.status == "valid"
    assert operation.paths == ("01-NOTES/durable.md",)
    assert "fact 0" in path.read_text(encoding="utf-8")
    assert not (vault / "01-NOTES/durable.md").exists()


def test_promote_plan_refuses_a_name_collision(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/taken.md", "# Taken\n\nexisting\n")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    collected = collected_now(vault, home, cfg)

    operation = plan([{"op": "promuovi", "ref": "m1", "title": "Taken"}], collected,
                     vault, cfg, "2026-12-11")[0]

    assert operation.status == "invalid"
    assert "already exists" in operation.reason
    assert (vault / "01-NOTES/taken.md").read_text(encoding="utf-8").endswith("existing\n")


def test_archive_plan_keeps_the_source_and_names_its_archive_path(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "02-PROJECTS/finished.md", "# Finished\n\ndone\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = note_ref(collected, "02-PROJECTS/finished.md")

    operation = plan([{"op": "archivia", "ref": ref}], collected, vault, cfg, "2026-12-11")[0]

    assert operation.status == "valid"
    assert operation.moved == (("02-PROJECTS/finished.md", "99-ARCHIVE/02-PROJECTS/finished.md"),)
    assert (vault / "02-PROJECTS/finished.md").is_file()


def test_merge_plan_refuses_to_merge_a_note_into_itself(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = note_ref(collected, "01-NOTES/seed.md")

    operation = plan([{"op": "unisci", "source": ref, "target": ref}], collected,
                     vault, cfg, "2026-12-11")[0]

    assert operation.status == "invalid"
    assert "same note" in operation.reason
    assert (vault / "01-NOTES/seed.md").is_file()


def test_link_plan_updates_only_a_note_with_an_existing_target(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = note_ref(collected, "01-NOTES/linker.md")

    operation = plan([{"op": "collega", "ref": ref, "old": "[[gone]]",
                       "new": "[[01-NOTES/seed.md]]"}], collected, vault, cfg, "2026-12-11")[0]

    assert operation.status == "valid"
    assert operation.modified == ("01-NOTES/linker.md",)
    assert "[[gone]]" in (vault / "01-NOTES/linker.md").read_text(encoding="utf-8")


def test_link_plan_refuses_a_missing_target(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = note_ref(collected, "01-NOTES/linker.md")

    operation = plan([{"op": "collega", "ref": ref, "old": "[[gone]]",
                       "new": "[[not here]]"}], collected, vault, cfg, "2026-12-11")[0]

    assert operation.status == "invalid"
    assert "does not name an existing note" in operation.reason
    assert "[[gone]]" in (vault / "01-NOTES/linker.md").read_text(encoding="utf-8")


def test_unknown_operation_is_invalid_without_changing_the_vault(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    collected = collected_now(vault, home, cfg)

    operation = plan([{"op": "inventa", "ref": "m1"}], collected, vault, cfg, "2026-12-11")[0]

    assert operation.status == "invalid"
    assert operation.reason == "Unknown operation."
    assert (vault / "01-NOTES/seed.md").is_file()


def test_a_reply_that_is_not_a_json_array_is_refused(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / "state"

    code = dream.run(vault=vault, home=home, base_state=state, config=config(),
                    ask=lambda _prompt: "I think you should dream note one.", now=NOW,
                    output=lambda _line: None)

    assert code == 1
    report = dream_diary.read(state)
    assert "the reply is not JSON" in report["error"]
    assert report["operations"] == []


def test_ask_model_error_keeps_only_the_redacted_tail(monkeypatch):
    stderr = "START-OF-NOISE " + ("filler text " * 80) + "END-MARKER"
    monkeypatch.setattr(
        dream.subprocess, "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 1, "", stderr))

    with pytest.raises(dream.DreamModelError) as caught:
        dream.ask_model("prompt", config(model_command=("fake-model",)))

    message = str(caught.value)
    assert message.startswith("exit 1")
    assert "END-MARKER" in message
    assert "START-OF-NOISE" not in message
    assert len(message) <= 320


def test_model_failure_diary_has_exit_code_safe_tail_and_usage_limit_words(tmp_path, monkeypatch, capsys):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / dream.STATE_NAME
    monkeypatch.setenv("MY_API_TOKEN", "supersecretvalue12345")
    fake_key = "sk-" + "ant-" + "abcdefghijklmnopqrstuvwx"
    stderr = ("START-OF-NOISE " + ("filler text " * 80)
              + f"Error: You've hit your usage limit. ANTHROPIC_API_KEY={fake_key} "
                "MY_API_TOKEN=supersecretvalue12345 Bearer zyxwvutsrqponmlk")
    original_run = subprocess.run

    def fake_model(command, *args, **kwargs):
        if isinstance(command, (list, tuple)) and command[:1] == ["fake-model"]:
            return subprocess.CompletedProcess(command, 1, "", stderr)
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(dream.subprocess, "run", fake_model)
    cfg = config(model_command=("fake-model",))

    code = dream.run(vault=vault, home=home, base_state=state, config=cfg, now=NOW, output=lambda _line: None)

    assert code == 1
    error = dream_diary.read(state)["error"]
    assert "exit 1" in error
    assert "usage limit" in error.lower()
    assert "START-OF-NOISE" not in error
    assert "sk-ant" not in error and "abcdefghijklmnopqrstuvwx" not in error
    assert "supersecretvalue12345" not in error and "zyxwvutsrqponmlk" not in error
    assert len(error) <= 450
    monkeypatch.setattr(dream, "resolve_vault_data", lambda: vault)
    monkeypatch.setattr(dream, "resolve_state_dir", lambda: tmp_path)
    assert dream.main(["--last"]) == 1
    assert "usage limit" in capsys.readouterr().out.lower()


# --- limits ------------------------------------------------------------


def test_promotions_are_bounded_by_the_operation_limit_only(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, [f"fact number {index}" for index in range(1, 6)])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    entries = [{"op": "promuovi", "ref": item.ref, "title": f"Title {item.ref}"} for item in collected.rows]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [op.status for op in operations] == ["valid"] * 5


def test_the_operation_limit_is_counted_over_valid_operations(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/a.md", "# A\n\none\n")
    commit_file(vault, "01-NOTES/b.md", "# B\n\ntwo\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config(max_operations=1)
    collected = collected_now(vault, home, cfg)
    refs = [note_ref(collected, rel) for rel in ("01-NOTES/a.md", "01-NOTES/b.md")]

    operations = plan([{"op": "archivia", "ref": ref} for ref in refs], collected, vault, cfg, "2026-12-11")

    assert [op.status for op in operations] == ["valid", "skipped"]


# --- proposal mode -----------------------------------------------------


def test_propose_writes_a_report_and_changes_nothing(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "02-PROJECTS/old.md", "# Old\n\ndone\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    state = tmp_path / "state"
    before = commits(vault)
    ref = note_ref(collected_now(vault, home, cfg), "02-PROJECTS/old.md")

    code = dream.run(vault=vault, home=home, base_state=state, config=cfg, mode="proponi", now=NOW,
                    ask=lambda _prompt: json.dumps([{"op": "archivia", "ref": ref}]),
                    output=lambda _line: None)

    assert code == 0
    assert commits(vault) == before
    assert _git(vault, "status", "--porcelain").strip() == ""
    assert (vault / "02-PROJECTS/old.md").is_file()
    reports = list((state / "proposals").glob("*.json"))
    assert len(reports) == 1
    assert dream_diary.read(state)["operations"][0]["op"] == "archivia"
    assert (state / "state.json").is_file()


def test_proposal_can_be_applied_later_with_no_model(tmp_path, monkeypatch):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    path = memory(home, ["a durable fact"])
    original = path.read_bytes()
    state = tmp_path / "state"
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = row_ref(collected, "a durable fact")
    before = commits(vault)
    output = []

    code = dream.run(vault=vault, home=home, base_state=state, config=cfg, now=NOW,
                    ask=lambda _prompt: json.dumps([{"op": "promuovi", "ref": ref, "title": "Durable"}]),
                    output=output.append)

    report = dream_diary.read(state)
    assert code == 0
    assert report["mode"] == "proponi"
    assert report["operations"][0]["status"] == "valid"
    assert commits(vault) == before
    assert _git(vault, "status", "--porcelain").strip() == ""
    assert "a durable fact" in (home / ".orca" / "bots" / "alpha" / "MEMORY.md").read_text(encoding="utf-8")
    assert report["proposal"] in output[0]
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    saved = proposals.load_for_vault(state, vault, report["proposal"])
    legacy = json.loads(saved.tranche)
    legacy["operations"][0]["memory"] = ""
    legacy_id = proposals.save(state, vault=vault, head=saved.head, log=saved.log,
                               tranche=json.dumps(legacy), timestamp=NOW.strftime("%Y%m%d-%H%M%S"))
    assert dream.run(vault=vault, home=home, base_state=state, config=config(model_command=()),
                     proposal=legacy_id, output=output.append) == 0
    result = dream_diary.read(state)["operations"][0]
    assert result["status"] == "applied"
    assert "memory" not in result
    assert path.read_bytes() == original


def test_proposal_only_pass_does_not_lose_its_row_and_can_be_applied_later(tmp_path, monkeypatch):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["The kiln was rebuilt in May."])
    state = tmp_path / "dreaming"
    cfg = config(mode="proponi")
    output = []
    first = dream.run(
        vault=vault, home=home, base_state=state, config=cfg, now=NOW, output=output.append,
        ask=lambda _prompt: json.dumps([{"op": "promuovi", "ref": "m1", "title": "Kiln rebuilt",
                                         "why": "Record the project milestone."}]))
    first_report = dream_diary.read(state)
    proposal = first_report["proposal"]
    prompts = []
    second = dream.run(
        vault=vault, home=home, base_state=state, config=cfg, now=NOW + timedelta(days=1),
        output=lambda _line: None, ask=lambda prompt: prompts.append(prompt) or "[]")

    assert first == second == 0
    assert first_report["operations"][0]["status"] == "valid"
    assert proposal
    assert len(prompts) == 1
    assert "The kiln was rebuilt in May." not in prompts[0]
    assert dream_diary.read(state)["proposal"] is None
    assert not (vault / "01-NOTES/kiln-rebuilt.md").exists()
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    monkeypatch.setattr(dream, "resolve_vault_data", lambda: vault)
    monkeypatch.setattr(dream, "resolve_state_dir", lambda: tmp_path)
    monkeypatch.setattr(dream, "resolve_home", lambda: home)
    assert dream.main(["apply", "--proposal", proposal]) == 0
    assert dream_diary.read(state)["operations"][0]["status"] == "applied"
    assert "The kiln was rebuilt in May." in (vault / "01-NOTES/kiln-rebuilt.md").read_text(encoding="utf-8")


def test_apply_refuses_to_change_a_dirty_vault(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/dirty.md", "# Dirty\n\none\n")
    (vault / "01-NOTES" / "dirty.md").write_text("# Dirty\n\nchanged by hand\n", encoding="utf-8")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / "state"
    before = commits(vault)

    code = dream.run(vault=vault, home=home, base_state=state, config=config(mode="applica"), now=NOW,
                    ask=lambda prompt: ('[{"op": "archivia", "ref": "v1"}]' if "Vault notes (changed" in prompt
                                        else '[{"confirm": true}]'),
                    output=lambda _line: None)

    assert code == 1
    assert commits(vault) == before
    assert "changed by hand" in (vault / "01-NOTES/dirty.md").read_text(encoding="utf-8")
    assert dream_diary.read(state)["operations"][0]["status"] == "failed"


# --- configuration and wiring ------------------------------------------


def test_config_defaults_make_the_command_safe_before_a_file_exists(tmp_path):
    vault = init_repo(tmp_path / "vault")
    cfg = load(vault)

    assert cfg.mode == "proponi"
    assert cfg.backlog_notes == 10
    assert cfg.archive_root == "99-ARCHIVE"
    assert "99-secrets" in cfg.exclude_folders
    assert "finance" in cfg.exclude_tags
    assert cfg.model_command == ()
    assert check_dreaming(vault) is None


def test_the_config_file_overrides_the_defaults(tmp_path):
    vault = init_repo(tmp_path / "vault")
    path = vault / "03-INFRA" / "agent-universal-layer" / "dreaming.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "mode: proponi\n"
        "promote_folder: notes\n"
        "model:\n"
        "  command: [ollama, run, llama3.2]\n"
        "exclude:\n"
        "  tags: [finance]\n"
        "limits:\n"
        "  operations: 3\n",
        encoding="utf-8",
    )

    cfg = load(vault)

    assert cfg.mode == "proponi"
    assert cfg.promote_folder == "notes"
    assert cfg.model_command == ("ollama", "run", "llama3.2")
    assert cfg.exclude_tags == ("finance",)
    assert cfg.max_operations == 3
    assert check_dreaming(vault).id == "dreaming"


def test_doctor_checks_the_executable_only_when_configured(tmp_path, monkeypatch):
    vault = init_repo(tmp_path / "vault")
    path = vault / "dream.yaml"
    monkeypatch.setenv("NEXGEN_DREAM_CONFIG", str(path))
    path.write_text("model:\n  command: [missing-dream-model-executable]\n", encoding="utf-8")
    assert check_dreaming(vault).severity.value == "warn"
    path.write_text("model:\n  command: [python]\n", encoding="utf-8")
    assert check_dreaming(vault).severity.value == "ok"


def test_a_bad_mode_is_refused_not_guessed(tmp_path):
    vault = init_repo(tmp_path / "vault")
    path = vault / "03-INFRA" / "agent-universal-layer" / "dreaming.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("mode: autopilot\n", encoding="utf-8")

    with pytest.raises(DreamConfigError):
        load(vault)


def test_the_command_is_registered_and_classified_as_a_write():
    parser = build_parser()
    args = parser.parse_args(["vault", "dream", "--check", "--json"])

    assert args.func is not None
    assert ("vault", "dream") in conventions.WRITES
    assert ("vault", "dream") in dict(help_text.visible_commands(parser))
    assert "vault dream" not in help_text.render(parser)


@pytest.fixture(autouse=True)
def forbid_orca_subprocess(monkeypatch):
    """Keep local bots out of this suite, including when it runs against an older revision."""
    original = subprocess.run

    def checked(command, *args, **kwargs):
        if isinstance(command, (list, tuple)) and command[0] == "orca":
            pytest.fail("Dreaming tried to run Orca")
        return original(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", checked)


def test_dream_applies_four_operations_in_linear_history(tmp_path, monkeypatch):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    path = memory(home, ["a durable fact"])
    original = path.read_bytes()
    commit_file(vault, "01-NOTES/source.md", "# Source\n\nKeep this text.\n")
    commit_file(vault, "01-NOTES/finished.md", "# Finished\n\nKeep this too.\n")
    commit_file(vault, "01-NOTES/links.md", "# Links\n\n[[missing]]\n")
    cfg = config(mode="applica")
    scan = collected_now(vault, home, cfg)
    reply = [
        {"op": "promuovi", "ref": row_ref(scan, "a durable fact"), "title": "Durable"},
        {"op": "unisci", "source": note_ref(scan, "01-NOTES/source.md"),
         "target": note_ref(scan, "01-NOTES/seed.md")},
        {"op": "archivia", "ref": note_ref(scan, "01-NOTES/finished.md")},
        {"op": "collega", "ref": note_ref(scan, "01-NOTES/links.md"),
         "old": "[[missing]]", "new": "[[seed]]"},
    ]
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    before = commits(vault)
    assert apply_reply(vault, home, tmp_path / "state", cfg, reply) == 0
    assert commits(vault) - before == 5
    assert not _git(vault, "rev-list", "--min-parents=2", "HEAD").strip()
    assert "Keep this text." in (vault / "01-NOTES/seed.md").read_text(encoding="utf-8")
    assert "status: archive" in (vault / "99-ARCHIVE/01-NOTES/finished.md").read_text(encoding="utf-8")
    assert (vault / "99-ARCHIVE/01-NOTES/source.md").is_file()
    assert "[[seed]]" in (vault / "01-NOTES/links.md").read_text(encoding="utf-8")
    assert (vault / "01-NOTES/durable.md").is_file()
    assert path.read_bytes() == original
    assert _git(vault, "status", "--porcelain").strip() == ""


def test_dream_refuses_a_move_during_the_model_pass(tmp_path, monkeypatch):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a durable fact"])
    before = commits(vault)
    monkeypatch.setenv("GROOM_NOPUSH", "1")

    def ask(_prompt):
        commit_file(vault, "01-NOTES/concurrent.md", "# Concurrent\n")
        return '[{"op": "promuovi", "ref": "m1", "title": "Durable"}]'

    assert dream.run(vault=vault, home=home, base_state=tmp_path / "state",
                    config=config(mode="applica"), ask=ask, now=NOW, output=lambda _l: None) == 1
    assert commits(vault) - before == 1
    assert not (vault / "01-NOTES/durable.md").exists()


def test_saved_proposal_refuses_the_changed_note_and_applies_the_other(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    cfg = config()
    commit_file(vault, "01-NOTES/finished.md", "# Finished\n")
    scan = collected_now(vault, home, cfg)
    reply = [{"op": "archivia", "ref": row.ref} for row in scan.notes]
    assert apply_reply(vault, home, state, cfg, reply) == 0
    proposal = dream_diary.read(state)["proposal"]
    commit_file(vault, "01-NOTES/seed.md", "# Seed\n\nEdited since approval.\n")
    before = commits(vault)
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    assert dream.run(vault=vault, home=home, base_state=state, config=config(model_command=()),
                     proposal=proposal, output=lambda _l: None) == 0
    verdicts = {op["paths"][0]: op["status"] for op in dream_diary.read(state)["operations"]}
    assert verdicts == {"01-NOTES/seed.md": "invalid", "01-NOTES/finished.md": "applied"}
    assert commits(vault) - before == 2
    assert "Edited since approval." in (vault / "01-NOTES/seed.md").read_text(encoding="utf-8")
    assert (vault / "99-ARCHIVE/01-NOTES/finished.md").is_file()


def test_real_vault_moving_after_clone_blocks_promotion(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    before = commits(vault)
    memory(home, ["a fact"])
    prepare = gate.prepare_clone
    run_audit = audit.run_audit
    messages = []

    def racing_clone(*args):
        clone = prepare(*args)
        assert _git(clone, "remote").strip() == ""
        commit_file(vault, "01-NOTES/concurrent.md", "# Concurrent\n")
        return clone

    monkeypatch.setattr(gate, "prepare_clone", racing_clone)
    monkeypatch.setattr(audit, "run_audit", lambda request, **_kw: run_audit(request, output=messages.append))
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    reply = [{"op": "promuovi", "ref": "m1", "title": "Fact"}]
    assert apply_reply(vault, home, state, config(mode="applica"), reply) == 5
    assert commits(vault) - before == 1
    assert not (vault / "01-NOTES/fact.md").exists()
    assert not (vault / "99-INDEX/vault-cleanup-backlog.md").exists()
    assert messages == ["The Vault changed during Dreaming."]
    assert Path(dream_diary.read(state)["quarantine"]).is_dir()


def test_archive_refuses_to_break_inbound_links(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    commit_file(vault, "01-NOTES/links.md", "# Links\n\n[[01-NOTES/seed]]\n")
    cfg = config(mode="applica")
    ref = note_ref(collected_now(vault, home, cfg), "01-NOTES/seed.md")
    before = commits(vault)
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    assert apply_reply(vault, home, state, cfg, [{"op": "archivia", "ref": ref}]) == 1
    assert commits(vault) == before
    assert (vault / "01-NOTES/seed.md").is_file()
    assert "still link" in dream_diary.read(state)["operations"][0]["reason"]


def test_backlog_rotates_old_notes_and_row_limit_keeps_pending_inputs(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    cfg = config(backlog_notes=1, max_rows=1)
    old = (NOW - timedelta(days=30)).timestamp()
    for name in ("seed", "older"):
        commit_file(vault, f"01-NOTES/{name}.md", f"# {name}\n")
        os.utime(vault / f"01-NOTES/{name}.md", (old, old))
    memory(home, ["one unrelated row", "2026-01-01. Prefer clear labels."])
    memory(home, ["prefer clear labels!"], bot="beta")
    first = collected_now(vault, home, cfg)
    assert [note.rel for note in first.notes] == ["01-NOTES/older.md"]
    assert [row.text for row in first.rows] == ["one unrelated row"]
    state = dream.next_state(DreamState(), first, NOW.strftime("%Y%m%d-%H%M%S"))
    second = collect(vault, home, cfg, state, now=NOW + timedelta(days=1))
    assert [note.rel for note in second.notes] == ["01-NOTES/seed.md"]
    assert [row.text for row in second.rows] == ["2026-01-01. Prefer clear labels."]


def test_light_repairs_link_and_leaves_identical_rows_to_the_model(tmp_path, monkeypatch):
    vault, home, state = init_bare(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    commit_file(vault, "01-NOTES/live.md", "# Live\n\n[[old/answer]]\n")
    commit_file(vault, "01-NOTES/answer.md", "# Answer\n")
    seen = [f"already reviewed {index}" for index in range(8)]
    memory(home, ["The answer is documented.", *seen])
    memory(home, ["The answer is documented."], bot="beta")
    cfg = config(mode="applica")
    first = collected_now(vault, home, cfg)
    stamp = NOW.strftime("%Y%m%d-%H%M%S")
    answer = next(note for note in first.notes if note.rel.endswith("answer.md"))
    dream.save_state(state / dream.STATE_FILE, DreamState(
        last_run=stamp, notes={answer.rel: answer.digest}, shown={answer.rel: stamp},
        rows={"alpha/MEMORY.md": [digest(row) for row in seen]}))
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    before = commits(vault)
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return "[]"

    assert dream.run(vault=vault, home=home, base_state=state, config=cfg, now=NOW,
                     ask=ask) == 0
    assert len(prompts) == 1 and "- m1 (alpha, beta): The answer is documented." in prompts[0]
    assert commits(vault) - before == 2
    assert "[[01-NOTES/answer.md]]" in (vault / "01-NOTES/live.md").read_text(encoding="utf-8")
    assert not (vault / "01-NOTES/the-answer-is-documented.md").exists()
    assert dream.load_state(state / dream.STATE_FILE).rows["beta/MEMORY.md"] == [digest("The answer is documented.")]


def test_dream_publication_uses_exact_audited_tip(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    remote = tmp_path / "remote"
    _git(tmp_path, "init", "--bare", str(remote))
    _git(vault, "remote", "add", "origin", str(remote))
    _git(vault, "push", "origin", "main")
    monkeypatch.delenv("GROOM_NOPUSH", raising=False)
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "origin")
    monkeypatch.delenv("KNOWLEDGE_VAULT_MIRRORS", raising=False)
    before = commits(vault)
    assert apply_reply(vault, home, state, config(mode="applica"), [{"op": "archivia", "ref": "v1"}]) == 0
    assert commits(vault) - before == 2
    assert _git(vault, "rev-parse", "HEAD") == _git(remote, "rev-parse", "refs/heads/main")
    assert dream_diary.read(state)["pushed"] is True


def test_dream_push_refusal_preserves_local_vault_and_memory(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    _git(vault, "remote", "add", "origin", str(tmp_path / "absent"))
    monkeypatch.delenv("GROOM_NOPUSH", raising=False)
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "origin")
    before = commits(vault)
    memory(home, ["A fact."])
    assert apply_reply(vault, home, state, config(mode="applica"),
                       [{"op": "promuovi", "ref": "m1", "title": "Fact"}]) == 1
    assert commits(vault) == before
    assert not (vault / "01-NOTES/fact.md").exists()
    assert not (vault / "99-INDEX/vault-cleanup-backlog.md").exists()
    assert _git(vault, "status", "--porcelain").strip() == ""


def test_last_renders_the_same_diary_as_text_and_json(tmp_path, monkeypatch, capsys):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / dream.STATE_NAME
    assert apply_reply(vault, home, state, config(), [{"op": "archivia", "ref": "v1", "why": "È conclusa."}]) == 0
    monkeypatch.setattr(dream, "resolve_vault_data", lambda: vault)
    monkeypatch.setattr(dream, "resolve_state_dir", lambda: tmp_path)
    assert dream.main(["--last"]) == 0
    line = capsys.readouterr().out.splitlines()[-1]
    assert "01-NOTES/seed.md" in line and "È conclusa." in line
    assert dream.main(["--last", "--json"]) == 0
    output = capsys.readouterr().out
    assert output.isascii()
    assert json.loads(output)["operations"][0]["status"] == "valid"
    assert json.loads(output)["operations"][0]["why"] == "È conclusa."


def test_related_notes_show_the_relevant_passage_and_exclude_sensitive_notes(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    commit_file(vault, "01-NOTES/maintenance.md",
                "# Maintenance\n\n" + "Irrelevant introduction. " * 25
                + "\n\nThe kiln PID controller uses a thermocouple.\n")
    commit_file(vault, "99-SECRETS/kiln.md", "# Kiln PID controller\nSensitive detail.\n")
    commit_file(vault, "01-NOTES/private.md",
                "---\ntags: [finance]\n---\n# Kiln PID controller\nPrivate detail.\n")
    memory(home, ["The kiln PID controller needs calibration.", "Coriander seedlings germinated."])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    prompt = dream.build_prompt(collected, cfg)
    memory_section = prompt.split("## Bot memory rows", 1)[1].split("## Vault notes", 1)[0]
    relevant, unrelated = memory_section.split("- m2", 1)
    assert "s1" in relevant and "01-NOTES/maintenance.md" in relevant and "Maintenance" in relevant
    assert "The kiln PID controller uses a thermocouple." in relevant
    assert "Irrelevant introduction." not in relevant
    assert "Sensitive detail." not in prompt and "Private detail." not in prompt
    assert "seedlings" in unrelated and "s1" not in unrelated


def test_related_notes_limit_the_number_and_length_of_passages(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    for suffix in "abcd":
        commit_file(vault, f"01-NOTES/{suffix}.md",
                    "# Kiln\n\n" + "Unrelated preamble. " * 30 + "PID controller settings. " * 30)
    memory(home, ["Kiln PID controller needs calibration."])
    matches = collected_now(vault, home, config()).related["m1"]
    assert [match.rel for match in matches] == [f"01-NOTES/{suffix}.md" for suffix in "abc"]
    assert all(len(match.passage) <= 900 and "PID controller" in match.passage for match in matches)


def test_prompt_keeps_single_bot_working_rules_and_private_pointers_out_of_the_vault(tmp_path):
    vault, home = init_repo(tmp_path / "vault"), tmp_path / "home"
    memory(home, ["The kiln was rebuilt in May."])
    cfg = config()

    prompt = dream.build_prompt(collected_now(vault, home, cfg), cfg)

    assert "single bot's working rules" in prompt
    for example in ("go to a new line after every sentence", "pass the text through a rewriting tool",
                    "how to treat a certain kind of request", "quota limits"):
        assert example in prompt
    assert "projects, decisions, state of machines and services, dates, and procedures" in prompt
    assert "If it is not clear which Vault note a fact belongs to, do not propose it." in prompt
    assert "only points to a private bot-memory file" in prompt


def test_append_uses_a_target_shown_under_the_fact(tmp_path, monkeypatch):
    vault, home, state = init_repo(tmp_path / "vault"), tmp_path / "home", tmp_path / "state"
    rel = "01-NOTES/maintenance.md"
    commit_file(vault, rel, "# Maintenance\n\nThe kiln PID controller uses a thermocouple.\n")
    path = memory(home, ["The kiln PID controller needs calibration.", "Coriander seedlings germinated.",
                         "The kiln thermocouple requires replacement."])
    original = path.read_bytes()
    cfg = config(mode="applica")
    reply = [
        {"op": "append", "ref": "m2", "target": "s1", "text": "Seedlings germinated."},
        {"op": "aggiungi", "ref": "m1", "target": "s1", "text": "Calibration is due.", "why": "Update the kiln note."},
        {"op": "append", "ref": "m3", "target": "s2", "text": "Replace the thermocouple."},
    ]
    monkeypatch.setenv("GROOM_NOPUSH", "1")
    before = commits(vault)
    assert apply_reply(vault, home, state, cfg, reply) == 0
    assert commits(vault) - before == 3
    assert (vault / rel).read_text(encoding="utf-8").endswith(
        f"- {NOW.date()} (alpha): Calibration is due.\n\n- {NOW.date()} (alpha): Replace the thermocouple.\n")
    assert path.read_bytes() == original
    report = dream_diary.read(state)
    assert [op["status"] for op in report["operations"]] == ["invalid", "applied", "applied"]
    assert _git(vault, "log", "-3", "--format=%s").count("Dreaming: aggiungi") == 2
