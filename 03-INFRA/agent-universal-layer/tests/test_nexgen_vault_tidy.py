"""`nexgen vault tidy`: what it collects, what it refuses, and what it writes.

No model is ever started: every pass injects a function that answers with a
JSON string. No test touches the real Vault or the real bots: each one builds a
git repository and a home under tmp_path.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault import tidy  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault.tidy_config import TidyConfig, TidyConfigError, load  # noqa: E402
from nexgen_core.vault.tidy_ops import plan  # noqa: E402
from nexgen_core.vault.tidy_sources import TidyState, collect  # noqa: E402

NOW = datetime.now(UTC)


# --- helpers -----------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, timeout=30)
    return result.stdout


def init_bare(path: Path) -> Path:
    """An empty git repository shaped like a Vault."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True, capture_output=True, timeout=30)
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
    body = "# Memory\n\n" + "\n".join(f"- {row}" for row in rows) + "\n"
    path.write_text(body, encoding="utf-8")
    return path


def config(**extra) -> TidyConfig:
    values = {"archive_root": "99-ARCHIVE", "promote_folder": "01-NOTES"}
    values.update(extra)
    return TidyConfig(**values)


def collected_now(vault: Path, home: Path, cfg: TidyConfig):
    return collect(vault, home, cfg, TidyState(), now=NOW)


def note_ref(collected, rel: str) -> str:
    return next(note.ref for note in collected.notes if note.rel == rel)


def row_ref(collected, start: str) -> str:
    return next(item.ref for item in collected.rows if item.text.startswith(start))


def apply_reply(vault: Path, home: Path, state: Path, cfg: TidyConfig, reply: object) -> int:
    return tidy.run(vault=vault, home=home, base_state=state, config=cfg,
                    ask=lambda _prompt: json.dumps(reply), now=NOW, output=lambda _line: None)


# --- check without a model ---------------------------------------------


def test_check_says_nothing_to_do_without_any_memory(tmp_path):
    vault = init_bare(tmp_path / "vault")
    home = tmp_path / "home"
    home.mkdir()
    state = tmp_path / "state"

    assert tidy.check(vault=vault, home=home, base_state=state, config=config(), output=lambda _l: None) == 1
    assert not (state / "state.json").exists()


def test_check_sees_a_new_bot_row(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact worth saving"])

    assert tidy.check(vault=vault, home=home, base_state=tmp_path / "state", config=config(),
                      output=lambda _l: None) == 0


def test_check_is_quiet_after_a_pass_that_applied_nothing(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / "state"
    cfg = config()

    assert apply_reply(vault, home, state, cfg, []) == 0
    assert tidy.check(vault=vault, home=home, base_state=state, config=cfg, output=lambda _l: None) == 1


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
    commit_file(vault, "01-NOTES/open.md", "# Open\n\nordinary\n")
    home = tmp_path / "home"
    home.mkdir()

    rels = {note.rel for note in collected_now(vault, home, config()).notes}

    assert "01-NOTES/open.md" in rels
    assert "99-SECRETS/keys.md" not in rels
    assert "01-NOTES/money.md" not in rels


def test_excluded_bot_and_tagged_row_are_skipped(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["ordinary fact", "a finance fact #finance"])
    memory(home, ["hidden fact"], bot="private")

    collected = collected_now(vault, home, config(exclude_bots=("private",)))

    texts = [item.text for item in collected.rows]
    assert texts == ["ordinary fact"]


def test_a_seen_row_is_not_collected_twice(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    first = collected_now(vault, home, cfg)
    state = TidyState(last_run="x", rows=first.row_snapshot, notes=first.note_snapshot,
                      memory_files=first.memory_snapshot)

    second = collect(vault, home, cfg, state, now=NOW)

    assert not second.rows and not second.notes


# --- operations --------------------------------------------------------


def test_promote_writes_the_note_removes_the_row_and_commits_once(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    path = memory(home, ["the build uses one lane"])
    cfg = config()
    before = commits(vault)
    ref = row_ref(collected_now(vault, home, cfg), "the build")

    code = apply_reply(vault, home, tmp_path / "state", cfg,
                       [{"op": "promuovi", "ref": ref, "title": "One build lane", "tags": ["build"]}])

    assert code == 0
    assert commits(vault) == before + 1
    note = vault / "01-NOTES" / "one-build-lane.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    assert "# One build lane" in text and "the build uses one lane" in text and "source: bot" in text
    assert "the build uses one lane" not in path.read_text(encoding="utf-8")


def test_promote_refuses_an_existing_note(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/taken.md", "# Taken\n\nalready here\n")
    home = tmp_path / "home"
    path = memory(home, ["a fact"])
    cfg = config()
    before = commits(vault)
    ref = row_ref(collected_now(vault, home, cfg), "a fact")

    apply_reply(vault, home, tmp_path / "state", cfg,
                [{"op": "promuovi", "ref": ref, "title": "Taken"}])

    assert commits(vault) == before
    assert "a fact" in path.read_text(encoding="utf-8")


def test_archive_moves_the_note_under_the_archive_root(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "02-PROJECTS/finished.md", "# Finished\n\ndone\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    before = commits(vault)
    ref = note_ref(collected_now(vault, home, cfg), "02-PROJECTS/finished.md")

    apply_reply(vault, home, tmp_path / "state", cfg, [{"op": "archivia", "ref": ref}])

    assert commits(vault) == before + 1
    assert not (vault / "02-PROJECTS/finished.md").exists()
    assert (vault / "99-ARCHIVE/02-PROJECTS/finished.md").is_file()


def test_archive_refuses_a_note_already_under_the_archive_root(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "99-ARCHIVE/old.md", "# Old\n\ndone\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()

    assert "99-ARCHIVE/old.md" not in {note.rel for note in collected_now(vault, home, cfg).notes}


def test_merge_appends_the_source_and_archives_it_in_one_commit(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/a.md", "# Alpha\n\nalpha body\n")
    commit_file(vault, "01-NOTES/b.md", "# Beta\n\nbeta body\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    before = commits(vault)
    collected = collected_now(vault, home, cfg)
    source, target = note_ref(collected, "01-NOTES/a.md"), note_ref(collected, "01-NOTES/b.md")

    apply_reply(vault, home, tmp_path / "state", cfg,
                [{"op": "unisci", "source": source, "target": target, "why": "same thing"}])

    assert commits(vault) == before + 1
    merged = (vault / "01-NOTES/b.md").read_text(encoding="utf-8")
    assert "Merged from Alpha" in merged and "alpha body" in merged
    assert not (vault / "01-NOTES/a.md").exists()
    assert (vault / "99-ARCHIVE/01-NOTES/a.md").is_file()


def test_merge_into_itself_is_refused(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    collected = collected_now(vault, home, cfg)
    ref = note_ref(collected, "01-NOTES/seed.md")
    before = commits(vault)

    apply_reply(vault, home, tmp_path / "state", cfg,
                [{"op": "unisci", "source": ref, "target": ref}])

    assert commits(vault) == before


def test_link_rewrites_exactly_one_broken_wikilink(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    before = commits(vault)
    ref = note_ref(collected_now(vault, home, cfg), "01-NOTES/linker.md")

    apply_reply(vault, home, tmp_path / "state", cfg,
                [{"op": "collega", "ref": ref, "old": "[[gone]]", "new": "[[01-NOTES/seed.md]]"}])

    assert commits(vault) == before + 1
    text = (vault / "01-NOTES/linker.md").read_text(encoding="utf-8")
    assert "[[01-NOTES/seed.md]]" in text and "[[gone]]" not in text


def test_link_to_a_missing_target_is_refused(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/linker.md", "# Linker\n\nSee [[gone]].\n")
    home = tmp_path / "home"
    home.mkdir()
    cfg = config()
    ref = note_ref(collected_now(vault, home, cfg), "01-NOTES/linker.md")
    before = commits(vault)

    apply_reply(vault, home, tmp_path / "state", cfg,
                [{"op": "collega", "ref": ref, "old": "[[gone]]", "new": "[[not here]]"}])

    assert commits(vault) == before


def test_an_unknown_operation_is_reported_and_nothing_changes(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    cfg = config()
    before = commits(vault)

    code = apply_reply(vault, home, tmp_path / "state", cfg, [{"op": "inventa", "ref": "m1"}])

    assert code == 0
    assert commits(vault) == before


def test_a_reply_that_is_not_a_json_array_is_refused(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, ["a fact"])
    state = tmp_path / "state"

    code = tidy.run(vault=vault, home=home, base_state=state, config=config(),
                    ask=lambda _prompt: "I think you should tidy note one.", now=NOW,
                    output=lambda _line: None)

    assert code == 1
    assert list(state.glob("*-reply.txt"))


# --- limits ------------------------------------------------------------


def test_at_most_one_fifth_of_the_rows_may_leave_memory(tmp_path):
    vault = init_repo(tmp_path / "vault")
    home = tmp_path / "home"
    memory(home, [f"fact number {index}" for index in range(1, 6)])
    cfg = config()
    collected = collected_now(vault, home, cfg)
    entries = [{"op": "promuovi", "ref": item.ref, "title": f"Title {item.ref}"} for item in collected.rows]

    operations = plan(entries, collected, vault, cfg, "2026-12-11")

    assert [op.status for op in operations] == ["valid", "skipped", "skipped", "skipped", "skipped"]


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

    code = tidy.run(vault=vault, home=home, base_state=state, config=cfg, mode="proponi", now=NOW,
                    ask=lambda _prompt: json.dumps([{"op": "archivia", "ref": ref}]),
                    output=lambda _line: None)

    assert code == 0
    assert commits(vault) == before
    assert _git(vault, "status", "--porcelain").strip() == ""
    assert (vault / "02-PROJECTS/old.md").is_file()
    reports = list(state.glob("*-proposal.json"))
    assert len(reports) == 1
    assert json.loads(reports[0].read_text(encoding="utf-8"))["operations"][0]["op"] == "archivia"
    assert not (state / "state.json").exists()


def test_apply_refuses_a_dirty_tree_before_asking_the_model(tmp_path):
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "01-NOTES/dirty.md", "# Dirty\n\none\n")
    (vault / "01-NOTES" / "dirty.md").write_text("# Dirty\n\nchanged by hand\n", encoding="utf-8")
    home = tmp_path / "home"
    memory(home, ["a fact"])

    code = tidy.run(vault=vault, home=home, base_state=tmp_path / "state", config=config(), now=NOW,
                    ask=lambda _prompt: pytest.fail("the model must not be asked"),
                    output=lambda _line: None)

    assert code == 1


# --- configuration and wiring ------------------------------------------


def test_config_defaults_make_the_command_safe_before_a_file_exists(tmp_path):
    vault = init_repo(tmp_path / "vault")
    cfg = load(vault)

    assert cfg.mode == "applica"
    assert cfg.archive_root == "99-ARCHIVE"
    assert "99-secrets" in cfg.exclude_folders
    assert "finance" in cfg.exclude_tags
    assert cfg.model_command == ()


def test_the_config_file_overrides_the_defaults(tmp_path):
    vault = init_repo(tmp_path / "vault")
    path = vault / "03-INFRA" / "agent-universal-layer" / "vault-tidy.yaml"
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


def test_a_bad_mode_is_refused_not_guessed(tmp_path):
    vault = init_repo(tmp_path / "vault")
    path = vault / "03-INFRA" / "agent-universal-layer" / "vault-tidy.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("mode: autopilot\n", encoding="utf-8")

    with pytest.raises(TidyConfigError):
        load(vault)


def test_the_command_is_registered_and_kept_off_the_person_s_page():
    args = build_parser().parse_args(["vault", "tidy", "--check", "--json"])

    assert args.func is not None
    assert ("vault", "tidy") in conventions.HIDDEN_WRITES
