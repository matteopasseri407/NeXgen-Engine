"""Regression tests for the real cross-platform ``nexgen-update`` command."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import REAL_VAULT, load_agent_sync_module

# Deadline-and-reap tests against the real updater: under `-n auto` machine
# load wins the race (verified 2026-10-17: failed in parallel, green serially),
# so the module is pinned to one worker. Nothing is skipped or removed.
pytestmark = pytest.mark.xdist_group("serial")

#: What the deadline does not cover and a loaded machine still pays for: starting the
#: command (a fresh interpreter measures 0.25s under `-n auto`, 16 workers, 16 cores)
#: and stopping its tree, which is `force_stop_process_tree`'s own 5s budget in
#: `nexgen_core/processes.py` plus the second `communicate(timeout=1)`. A wait here is
#: the deadline the test declares plus that room, so it scales with the deadline.
#: Kept below the 30s the silent command sleeps, so an updater that ignores its
#: deadline still fails this module instead of waiting forever.
COMMAND_START_SECONDS = 15.0
DEADLINE_MARGIN = 5.0

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "nexgen update test",
        "GIT_AUTHOR_EMAIL": "nexgen-update-test-identity",
        "GIT_COMMITTER_NAME": "nexgen update test",
        "GIT_COMMITTER_EMAIL": "nexgen-update-test-identity",
    }
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env
    )


def _write_release(repo: Path, version: str, previous: str | None = None) -> None:
    (repo / "03-INFRA").mkdir(exist_ok=True)
    (repo / "03-INFRA" / ".gitkeep").touch()
    (repo / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    changelog = f"## [{version}] - 2026-08-01\n\n### Changed\n\n- Release {version}.\n"
    if previous:
        changelog += f"\n## [{previous}] - 2026-07-31\n\n### Added\n\n- Release {previous}.\n"
    (repo / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    # The command entry the hardened updater drives post-merge: it must be
    # part of every fixture release, because a tree without it fails closed
    # before anything moves. It is a minimal honest executable (doctor
    # reports a readable summary, apply succeeds), so success-path tests
    # exercise the real invocation shape; failure-path tests keep faking
    # _run on top of it.
    entry = repo / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(
        '"""Fixture command entry (minimal honest target, never the real CLI)."""\n'
        "import sys\n"
        "verbs = sys.argv[1:]\n"
        "if verbs[:2] == ['doctor', '--summary']:\n"
        "    print('FAIL=0 OK=1 WARN=0 UNDETERMINED=0')\n"
        "elif verbs[:1] == ['apply']:\n"
        "    pass\n"
        "else:\n"
        "    print(f'fixture entry: unknown verbs {verbs}', file=sys.stderr)\n"
        "    sys.exit(2)\n",
        encoding="utf-8",
    )
    _git(repo, "add", "VERSION", "CHANGELOG.md", "03-INFRA/.gitkeep", str(entry.relative_to(repo)))
    _git(repo, "commit", "-m", f"release v{version}")
    _git(repo, "tag", f"v{version}")


def _tree_entry(engine: Path) -> list[str]:
    import sys as _sys

    return [_sys.executable, str(engine / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py")]


def _upgrade_fixture(tmp_path: Path) -> tuple[Path, Path]:
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-b", "main")
    _write_release(origin, "0.1.0")

    engine = tmp_path / "engine"
    _git(tmp_path, "clone", str(origin), str(engine))

    _write_release(origin, "0.2.0", previous="0.1.0")
    return origin, engine


def _env(engine: Path, data: Path | None = None) -> dict[str, str]:
    return {
        **os.environ,
        "AGENT_ENGINE_ROOT": str(engine / "03-INFRA"),
        "AGENT_VAULT_DATA": str(data or engine),
        # The updater takes the host lock in the state directory it is given.
        # Without this a test would lock the developer's real one.
        "AGENT_STATE_DIR": str(engine.parent / "state"),
    }


def _split_vault(tmp_path: Path, engine: Path) -> Path:
    """A private data clone beside the engine: the machine that publishes the engine pin."""
    data = tmp_path / "data"
    (data / "99-INDEX").mkdir(parents=True)
    _git(data, "init", "-q", "-b", "main")
    (data / "99-INDEX" / "ENGINE-PIN.txt").write_text(_git(engine, "rev-parse", "HEAD").stdout, encoding="utf-8")
    _git(data, "add", "-A")
    _git(data, "commit", "-q", "-m", "seed engine pin")
    return data


def test_release_without_command_entry_is_refused_before_engine_moves(tmp_path, monkeypatch):
    origin, engine = _upgrade_fixture(tmp_path)
    entry = "03-INFRA/scripts/nexgen_core/cli/__init__.py"
    _git(origin, "rm", entry)
    _git(origin, "commit", "-m", "broken release tree")
    _git(origin, "tag", "-d", "v0.2.0")
    _git(origin, "tag", "v0.2.0")
    updater = _load_updater()
    before = _git(engine, "rev-parse", "HEAD").stdout
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 1
    assert _git(engine, "rev-parse", "HEAD").stdout == before


def test_pin_write_failure_preserves_previous_pin_and_skips_publication(tmp_path, monkeypatch):
    from nexgen_core import files
    updater = _load_updater()
    pin = tmp_path / "ENGINE-PIN.txt"
    pin.write_text("previous-pin\n")
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(updater, "_run", run)

    def replace(*args):
        raise OSError("synthetic failed rename")

    monkeypatch.setattr(files.os, "replace", replace)
    with pytest.raises(updater.UpdateError):
        updater._commit_split_pin(pin_file=pin, target_head="new-pin", target="v0.2.0",
                                  data_repo=tmp_path, entry=["synthetic-cli"])
    assert pin.read_text() == "previous-pin\n"
    assert calls == []


def _bare_env(engine: Path, home: Path) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"AGENT_VAULT_DATA", "KNOWLEDGE_VAULT_PATH", "USERPROFILE"}
    }
    env.update({
        "AGENT_ENGINE_ROOT": str(engine / "03-INFRA"), "HOME": str(home),
        "AGENT_STATE_DIR": str(engine.parent / "state"),
    })
    return env


def test_unattended_ceiling_allows_only_patch_jumps():
    """The self-updater's contract, unit-pinned: --unattended takes a patch
    jump (same major.minor) and refuses minor or major ones, naming the
    interactive recovery instead of asking. Untested until v2.3.0."""
    import pytest as _pytest

    updater = _load_updater()
    updater._assert_within_unattended_ceiling("2.1.8", "v2.1.9")  # patch: ok
    with _pytest.raises(updater.UpdateError, match="unattended update refuses"):
        updater._assert_within_unattended_ceiling("2.1.8", "v2.2.0")  # minor: no
    with _pytest.raises(updater.UpdateError, match="unattended update refuses"):
        updater._assert_within_unattended_ceiling("2.1.8", "v3.0.0")  # major: no


def test_a_machine_can_raise_its_ceiling_to_minor_but_never_to_major(tmp_path):
    updater = _load_updater()
    state = tmp_path / "state"
    assert updater._read_ceiling(state) == "patch"
    assert updater.main(["--set-unattended-ceiling", "minor"], environ={"AGENT_STATE_DIR": str(state)}) == 0
    assert updater._read_ceiling(state) == "minor"
    updater._assert_within_unattended_ceiling("2.13.0", "v2.14.0", "minor")
    with pytest.raises(updater.UpdateError, match="major version change"):
        updater._assert_within_unattended_ceiling("2.13.0", "v3.0.0", "minor")


def test_an_unreadable_ceiling_falls_back_to_patch(tmp_path):
    updater = _load_updater()
    (tmp_path / updater.CEILING_FILE).write_text("major\n", encoding="utf-8")
    assert updater._read_ceiling(tmp_path) == "patch"


def test_unattended_refuses_minor_jump_without_moving_head(tmp_path, capsys):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(["--unattended"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert "unattended update refuses" in capsys.readouterr().err


def test_bare_command_discovers_default_split_vault(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    home = tmp_path / "home"
    data = home / "KnowledgeVault"
    data.mkdir(parents=True)
    _git(data, "init", "-b", "main")
    (data / "note.md").write_text("private data\n", encoding="utf-8")
    _git(data, "add", "note.md")
    _git(data, "commit", "-m", "seed data")

    result = updater.main(
        ["--check"], environ=_bare_env(engine, home)
    )

    assert result == 0
    assert f"Data:   {data.resolve()}" in capsys.readouterr().out


def test_bare_command_without_default_vault_keeps_single_clone(tmp_path):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    home = tmp_path / "empty-home"

    engine_repo, data_repo = updater.resolve_repositories(_bare_env(engine, home))

    assert engine_repo == engine.resolve()
    assert data_repo == engine.resolve()


def test_check_reports_release_without_moving_head(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(["--check"], environ=_env(engine))

    assert result == 0
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    output = capsys.readouterr()
    assert "Current: v0.1.0" in output.out
    assert "Latest released target: v0.2.0" in output.out
    assert "No installed files or branch were changed" in output.out


def test_yes_merges_release_without_detaching_head(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert _git(engine, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    output = capsys.readouterr().out
    assert "v0.2.0 installed: doctor reports no failures" in output


def test_declined_confirmation_moves_nothing(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(
        ["--allow-unverified"], environ=_env(engine), input_fn=lambda _prompt: "no"
    )

    assert result == 0
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "Update cancelled" in capsys.readouterr().out


def test_an_unsaved_note_in_the_vault_does_not_stop_the_update(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    data = tmp_path / "data"
    data.mkdir()
    _git(data, "init", "-b", "main")
    note = data / "note.md"
    note.write_text("committed\n", encoding="utf-8")
    _git(data, "add", "note.md")
    _git(data, "commit", "-m", "seed data")
    note.write_text("work in progress\n", encoding="utf-8")

    monkeypatch.setattr(updater, "_commit_split_pin", lambda **_kwargs: None)  # the pin has its own tests
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine, data))

    assert result == 0
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() != before
    assert note.read_text(encoding="utf-8") == "work in progress\n"


def test_an_unsaved_file_beside_the_engine_does_not_stop_the_update(tmp_path):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    (engine / "local-work.txt").write_text("do not overwrite\n", encoding="utf-8")

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() != before
    assert (engine / "local-work.txt").read_text(encoding="utf-8") == "do not overwrite\n"


def test_detached_engine_checkout_is_refused(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    _git(engine, "checkout", "--detach", before)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "engine checkout is detached" in capsys.readouterr().err


def test_missing_noninteractive_confirmation_fails_without_moving(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    def eof(_prompt):
        raise EOFError

    from nexgen_core import i18n

    i18n.set_language("en")
    try:
        result = updater.main(["--allow-unverified"], environ=_env(engine), input_fn=eof)
    finally:
        i18n.set_language(None)

    assert result == 2  # the updater never waits and never calls it a failure: exit 2 means "a yes is needed"
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    err = capsys.readouterr().err
    assert "A confirmation is needed" in err
    assert "nexgen update --check" in err and "nexgen update --yes" in err


def test_unknown_target_fails_closed(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    from nexgen_core import i18n

    i18n.set_language("it")
    try:
        result = updater.main(
            ["--check", "--target", "v9.9.9"], environ=_env(engine)
        )
    finally:
        i18n.set_language(None)

    assert result == 1
    said = capsys.readouterr().err
    assert "v9.9.9 non è una versione pubblicata" in said
    # The remedy: the published versions, by name.
    assert "Le ultime pubblicate: v0.2.0, v0.1.0." in said and "--target" in said


@pytest.mark.parametrize("status", ["bad", "untrusted"])
def test_wrong_or_foreign_release_signature_is_rejected(tmp_path, capsys, monkeypatch, status):
    """Both a forged signature and a valid one by an unpinned key stop the
    update, even interactively and even for --check. Real signatures for these
    cases are in test_nexgen_release_trust; this pins the updater's policy."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    monkeypatch.setattr(updater, "verify_release_tag", lambda *_a, **_k: updater.TagVerdict(status, "synthetic"))

    # 70, not the generic 1: the heartbeat turns it into an alert.
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == updater.EXIT_REFUSED == 70
    assert updater.main(["--check"], environ=_env(engine)) == updater.EXIT_REFUSED

    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "not signed by a trusted release key" in capsys.readouterr().err


def test_unverifiable_release_installs_with_a_plain_note_in_every_mode(tmp_path, capsys, monkeypatch):
    """No verifier on the machine must never strand the user: install with one
    plain line and no question. Forged or foreign signatures still refuse,
    pinned by the test above."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: no verifier", no_verifier=True))

    assert updater.main(["--check"], environ=_env(engine)) == 0

    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    assert updater.main(["--yes"], environ=_env(engine)) == 0
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() != before
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    out = capsys.readouterr().out
    assert "gpg" not in out and "allow-unverified" not in out


def test_unverifiable_release_installs_interactively_without_crypto_questions(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: no verifier", no_verifier=True))

    asked = []
    result = updater.main([], environ=_env(engine), input_fn=lambda p: asked.append(p) or "yes")

    assert result == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert all("gpg" not in p and "verif" not in p.lower() for p in asked)


def test_unattended_unverifiable_release_installs_instead_of_stranding_the_fleet(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _patch_upgrade(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: no verifier", no_verifier=True))

    assert updater.main(["--unattended"], environ=_env(engine)) == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.1"


def _patch_upgrade(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-b", "main")
    _write_release(origin, "0.1.0")
    engine = tmp_path / "engine"
    _git(tmp_path, "clone", str(origin), str(engine))
    _write_release(origin, "0.1.1", previous="0.1.0")
    return origin, engine


def test_unsigned_release_refuses_in_every_mode_without_the_flag(tmp_path, capsys, monkeypatch):
    """Anyone able to publish an unsigned tag must not own the fleet: no
    prompt, no install, in every mode. The flag is the only way past."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: lightweight tag"))
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    asked = []
    assert updater.main([], environ=_env(engine), input_fn=lambda p: asked.append(p) or "yes") == 70
    assert asked == []
    assert updater.main(["--yes"], environ=_env(engine)) == updater.EXIT_REFUSED == 70
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "could not be verified" in capsys.readouterr().err


def test_unattended_unsigned_release_refuses(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _patch_upgrade(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: lightweight tag"))

    assert updater.main(["--unattended"], environ=_env(engine)) == 1
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"


def test_allow_unverified_still_opens_unsigned_releases(tmp_path, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    monkeypatch.setattr(updater, "verify_release_tag",
                        lambda *_a, **_k: updater.TagVerdict("unverifiable", "synthetic: lightweight tag"))

    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"


def test_unverifiable_release_warns_interactively_without_mislabeling_it(tmp_path, capsys):
    """The fixture's lightweight tag has no signature and the fixture ships no
    trust anchor: that is "cannot verify", not "tampered", and the wording
    must not accuse the release of being forged."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    result = updater.main(["--check"], environ=_env(engine))

    assert result == 0
    error = capsys.readouterr().err
    assert "could not be verified" in error
    assert "lightweight tag" in error
    assert "forged" not in error and "not signed by a trusted" not in error


def test_local_only_semver_tag_is_not_treated_as_a_release(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _git(engine, "tag", "v9.9.9")

    result = updater.main(["--check"], environ=_env(engine))

    assert result == 0
    output = capsys.readouterr().out
    assert "Latest released target: v0.2.0" in output
    assert "v9.9.9" not in output


def test_release_tag_with_mismatched_version_is_rejected_before_merge(tmp_path, capsys):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    _write_release(origin, "0.3.1", previous="0.2.0")
    _git(origin, "tag", "-d", "v0.3.1")
    _git(origin, "tag", "v0.3.0")

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "contains VERSION='0.3.1'; expected '0.3.0'" in capsys.readouterr().err


def test_single_clone_preserves_local_data_commit_with_a_merge(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    local = engine / "local-commit.txt"
    local.write_text("keep this history\n", encoding="utf-8")
    _git(engine, "add", "local-commit.txt")
    _git(engine, "commit", "-m", "local engine history")
    _git(engine, "config", "user.name", "nexgen merge test")
    _git(engine, "config", "user.email", "nexgen-merge-test@localhost")
    local_commit = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert local.read_text(encoding="utf-8") == "keep this history\n"
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    parents = _git(engine, "rev-list", "--parents", "-n", "1", "HEAD").stdout.split()
    assert len(parents) == 3
    assert local_commit in parents[1:]
    assert "git merge --no-edit v0.2.0" in capsys.readouterr().out


def test_split_engine_history_must_fast_forward(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    local = engine / "local-engine-change.txt"
    local.write_text("keep this engine history\n", encoding="utf-8")
    _git(engine, "add", "local-engine-change.txt")
    _git(engine, "commit", "-m", "local engine history")
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    data = tmp_path / "data"
    data.mkdir()
    _git(data, "init", "-b", "main")
    (data / "note.md").write_text("clean\n", encoding="utf-8")
    _git(data, "add", "note.md")
    _git(data, "commit", "-m", "seed data")

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine, data))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "is not a fast-forward" in capsys.readouterr().err


@pytest.mark.parametrize("known", [True, False])
def test_the_joining_commit_is_made_without_asking_who_the_person_is(tmp_path, monkeypatch, known):
    """A person who never told git a name still updates; one who did signs with their own, and nothing is configured."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    (engine / "local.md").write_text("mine\n", encoding="utf-8")
    _git(engine, "add", "local.md")
    _git(engine, "commit", "-m", "local history")
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    _git(engine, "config", "user.useConfigOnly", "true")
    if known:
        _git(engine, "config", "user.name", "Zoë")
        _git(engine, "config", "user.email", "zoe@localhost")
    config = (engine / ".git" / "config").read_bytes()

    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0

    assert (engine / ".git" / "config").read_bytes() == config
    author = subprocess.run(["git", "-C", str(engine), "log", "-1", "--format=%an"], capture_output=True, check=True)
    assert author.stdout.decode("utf-8").strip() == ("Zoë" if known else "NeXgen Engine")


def test_explicit_downgrade_is_refused(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0
    capsys.readouterr()
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(
        ["--check", "--target", "v0.1.0"],
        environ=_env(engine),
    )

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "refusing to downgrade" in capsys.readouterr().err


def test_post_merge_steps_never_touch_PATH(tmp_path, capsys, monkeypatch):
    """The v2.3.0 contract: after the merge deletes the transitional
    launchers, provisioning, pin and doctor must not depend on PATH shims.
    Every post-merge step goes through the merged tree's own entry -- and
    `main` no longer even accepts a `which` resolver to consult."""
    import inspect

    updater = _load_updater()
    assert "which" not in inspect.signature(updater.main).parameters
    _origin, engine = _upgrade_fixture(tmp_path)
    entry = _tree_entry(engine)
    real_run = updater._run

    def fake_entry(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_entry)
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: (0, 0))

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"
    assert "doctor reports no failures" in capsys.readouterr().out


def test_split_pin_is_committed_before_provisioning(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    current_head = _git(engine, "rev-parse", "HEAD").stdout.strip()
    target_head = _git(origin, "rev-parse", "v0.2.0^{commit}").stdout.strip()
    data = tmp_path / "data"
    pin = data / "99-INDEX" / "ENGINE-PIN.txt"
    pin.parent.mkdir(parents=True)
    _git(data, "init", "-b", "main")
    pin.write_text(f"{current_head}\n", encoding="utf-8")
    _git(data, "add", "99-INDEX/ENGINE-PIN.txt")
    _git(data, "commit", "-m", "seed engine pin")
    events = []
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_commands(args, **kwargs):
        if args == entry + ["vault", "push", "-m", "Pin NeXgen Engine to v0.2.0", "--", "99-INDEX/ENGINE-PIN.txt"]:
            assert pin.read_text(encoding="utf-8").strip() == target_head
            _git(data, "add", "--", args[-1])
            _git(data, "commit", "-m", "publish engine pin")
            events.append("pin")
            return subprocess.CompletedProcess(args, 0, "", "")
        if args == entry + ["apply"]:
            assert pin.read_text(encoding="utf-8").strip() == target_head
            events.append("sync")
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_commands)
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: (0, 0))

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine, data))

    assert result == 0
    assert events == ["pin", "sync"]
    assert pin.read_text(encoding="utf-8").strip() == target_head
    assert _git(data, "status", "--porcelain").stdout == ""
    output = capsys.readouterr().out
    assert "update 99-INDEX/ENGINE-PIN.txt through nexgen vault push" in output
    assert "doctor reports no failures" in output


def test_failed_split_pin_publish_stops_before_provisioning(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    current_head = _git(engine, "rev-parse", "HEAD").stdout.strip()
    data = tmp_path / "data"
    pin = data / "99-INDEX" / "ENGINE-PIN.txt"
    pin.parent.mkdir(parents=True)
    _git(data, "init", "-b", "main")
    pin.write_text(f"{current_head}\n", encoding="utf-8")
    _git(data, "add", "99-INDEX/ENGINE-PIN.txt")
    _git(data, "commit", "-m", "seed engine pin")
    sync_called = False
    real_run = updater._run
    entry = _tree_entry(engine)

    def fail_pin_publish(args, **kwargs):
        nonlocal sync_called
        if args == entry + ["vault", "push", "-m", "Pin NeXgen Engine to v0.2.0", "--", "99-INDEX/ENGINE-PIN.txt"]:
            return subprocess.CompletedProcess(args, 1, "", "simulated push failure")
        if args == entry + ["apply"]:
            sync_called = True
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fail_pin_publish)
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine, data))

    assert result == 1
    assert sync_called is True  # the rollback re-applies the restored tree
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    error = capsys.readouterr().err
    assert "private engine pin was not published" in error
    assert "Rolled back to v0.1.0" in error


def test_unreadable_pre_upgrade_doctor_blocks_before_merge(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: (None, 1))

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert "pre-upgrade doctor did not return a readable" in capsys.readouterr().err


def test_failed_provisioning_rolls_back_to_the_previous_head(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_sync(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 1, "", "simulated sync failure")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_sync)
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    error = capsys.readouterr().err
    assert "nexgen sync failed" in error
    assert "Rolled back to v0.1.0" in error


@pytest.mark.parametrize("failure", ["apply", "doctor"])
def test_operational_exception_after_merge_keeps_recovery_instructions(tmp_path, capsys, monkeypatch, failure):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    entry = _tree_entry(engine)
    real_run = updater._run
    doctors = 0

    def failing_command(args, **kwargs):
        nonlocal doctors
        if args == entry + ["doctor", "--summary"]:
            doctors += 1
            if failure == "doctor" and doctors == 2:
                raise OSError("synthetic private payload")
        if failure == "apply" and args == entry + ["apply"]:
            raise OSError("synthetic private payload")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", failing_command)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert (engine / "VERSION").read_text().strip() == "0.1.0"
    error = capsys.readouterr().err
    assert "Rolled back to v0.1.0" in error
    assert "synthetic private payload" not in error


def test_command_launch_failure_is_an_update_error(tmp_path, monkeypatch):
    updater = _load_updater()

    def unavailable(*args, **kwargs):
        raise OSError("synthetic private payload")

    monkeypatch.setattr(updater.subprocess, "Popen", unavailable)
    with pytest.raises(updater.UpdateError) as error:
        updater._run([sys.executable, "-c", "pass"], cwd=tmp_path)
    assert "OSError" in str(error.value)
    assert "synthetic private payload" not in str(error.value)


def test_every_update_command_is_spawned_without_a_console_window(tmp_path, monkeypatch):
    """Il battito orario non ha console: senza i flag ogni `git` ne aprirebbe una."""
    updater = _load_updater()
    seen: list[dict] = []
    real_popen = updater.subprocess.Popen

    def observed(argv, **kwargs):
        seen.append(kwargs)
        return real_popen([sys.executable, "-c", "pass"], cwd=str(tmp_path), text=True)

    monkeypatch.setattr(updater.subprocess, "Popen", observed)
    monkeypatch.setattr(updater, "no_window_kwargs", lambda: {"creationflags": 0x08000000})

    updater._run(["git", "--version"], cwd=tmp_path)

    assert seen[0]["creationflags"] == 0x08000000


def test_merge_failure_after_ref_moved_is_rolled_back(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    real_run = updater._run

    def failure_after_merge(args, **kwargs):
        result = real_run(args, **kwargs)
        if "merge" in args and "--no-edit" in args:
            return subprocess.CompletedProcess(args, 1, result.stdout, "synthetic post-merge failure")
        return result

    monkeypatch.setattr(updater, "_run", failure_after_merge)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert (engine / "VERSION").read_text().strip() == "0.1.0"
    error = capsys.readouterr().err
    assert "Rolled back to v0.1.0" in error


def test_live_silent_update_command_obeys_deadline_and_is_reaped(tmp_path, monkeypatch):
    """The command is stopped at its deadline and reaped, so no orphan keeps running.

    The wait here is the deadline the test declares plus the room a loaded machine
    needs to start the command and stop its tree (`COMMAND_START_SECONDS`): the
    property is that the deadline is obeyed, not that 1.5s of wall clock was enough
    for this machine to get there. It stays under the command's own 30s sleep, so an
    updater that ignores its deadline still fails here.
    """
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    updater = _load_updater()
    monkeypatch.setattr(updater, "COMMAND_TIMEOUT_SECONDS", 0.15, raising=False)
    budget = COMMAND_START_SECONDS + updater.COMMAND_TIMEOUT_SECONDS * DEADLINE_MARGIN
    real_popen = subprocess.Popen
    launched = []

    def tracked(args, **kwargs):
        proc = real_popen(args, **kwargs)
        if args[0] == sys.executable:
            launched.append(proc)
        return proc

    monkeypatch.setattr(updater.subprocess, "Popen", tracked)
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(updater._run, [sys.executable, "-c", "import time; time.sleep(30)"], cwd=tmp_path)
    try:
        with pytest.raises(updater.UpdateError, match="timeout"):
            try:
                future.result(timeout=budget)
            except TimeoutError:
                pytest.fail("updater command stayed alive beyond its deadline")
        assert launched[0].returncode is not None
    finally:
        for proc in launched:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=budget)
        pool.shutdown(wait=True)


def test_a_conflicted_merge_whose_abort_fails_never_reaches_the_folder(tmp_path, monkeypatch):
    updater = _load_updater()
    _, engine = _upgrade_fixture(tmp_path)
    _git(engine, "config", "user.name", "nexgen merge test")
    _git(engine, "config", "user.email", "nexgen-merge-test@localhost")
    changelog = engine / "CHANGELOG.md"
    changelog.write_text("Local conflicting changelog.\n", encoding="utf-8")
    _git(engine, "add", "CHANGELOG.md")
    _git(engine, "commit", "-m", "local conflicting edit")
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    real_run = updater._run

    def failed_abort(args, **kwargs):
        if args[-2:] == ["merge", "--abort"]:
            return subprocess.CompletedProcess(args, 1, "", "synthetic failed abort")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", failed_abort)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert changelog.read_text(encoding="utf-8") == "Local conflicting changelog.\n"  # no conflict markers left
    assert _git(engine, "status", "--porcelain").stdout == ""


def test_new_doctor_failure_is_rolled_back(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    doctor_results = iter(((0, 0), (1, 1)))
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: next(doctor_results))
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_sync(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_sync)
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    error = capsys.readouterr().err
    assert "introduced new failures: before=0, after=1" in error
    assert "Rolled back to v0.1.0" in error


def test_a_way_back_that_cannot_finish_says_which_command_repairs_it(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    doctor_results = iter(((0, 0), (1, 1)))
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: next(doctor_results))
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_sync_and_broken_reset(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        if args[-3:] == ["reset", "--keep", previous]:
            raise updater.UpdateError("synthetic reset failure")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_sync_and_broken_reset)
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == updater.EXIT_ROLLBACK_FAILED  # a wrapper can tell this from "restored"
    error = capsys.readouterr().err
    assert "going back failed too" in error
    assert "nexgen update --yes" in error and "git -C" not in error
    assert "Rolled back" not in error


def test_provisioner_installs_real_command_on_both_platforms(sandbox):
    from nexgen_core.shims import LEGACY_ALIASES

    module = load_agent_sync_module(sandbox)
    # The alias table has one owner (nexgen_core.shims); agent_sync is only the
    # entry point, so a second copy there would be a table kept in step by hand.
    assert not hasattr(module, "LINKED_COMMANDS")
    assert LEGACY_ALIASES["nexgen-update"] == ["update"]
    scripts = REAL_VAULT / "03-INFRA" / "scripts"
    # Since v2.3.0 the update reaches the engine through the tree entry,
    # never through a transitional twin: those files are gone for good and
    # the updater drives `cli/__init__.py` directly (see
    # test_post_merge_steps_never_touch_PATH).
    assert (scripts / "nexgen_core" / "cli" / "__init__.py").is_file()
    assert (scripts / "nexgen_core" / "updater.py").is_file()
    assert not list(scripts.glob("*.sh")) and not list(scripts.glob("*.ps1"))


def test_tree_entry_answers_help_on_any_platform():
    """The execution proof that replaced the deleted `.ps1` launcher test:
    the tree entry the hardened updater drives answers `--help` with the
    running interpreter, on Linux and on Windows alike (no shell twin in
    the middle)."""
    entry = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py"
    result = subprocess.run(
        [sys.executable, str(entry), "--help"],
        capture_output=True, text=True, check=False, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Traceback" not in result.stderr


def test_conflicted_merge_is_rolled_back_instead_of_leaving_markers(tmp_path, capsys):
    """The merge ran with _git's default check=True, so a conflict raised
    straight out of the call and no cleanup ever executed. The updater printed
    an error and returned 1 while leaving the repository mid-merge, with
    <<<<<<< markers inside AGENTS.md and the generated CLI configs -- the files
    the CLIs read as instructions, and in the single-clone topology that tree
    IS the user's live install. A failed update has to leave nothing behind.
    """
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    _git(engine, "config", "user.name", "nexgen merge test")
    _git(engine, "config", "user.email", "nexgen-merge-test@localhost")
    changelog = engine / "CHANGELOG.md"
    changelog.write_text(
        "## [0.1.0] - 2026-07-30\n\n### Changed\n\n- Local divergent edit.\n",
        encoding="utf-8",
    )
    _git(engine, "add", "CHANGELOG.md")
    _git(engine, "commit", "-m", "local changelog edit")
    head_before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == head_before
    assert "<<<<<<<" not in changelog.read_text(encoding="utf-8"), "conflict markers left in the live tree"
    assert not (engine / ".git" / "MERGE_HEAD").exists(), "repository left mid-merge"
    status = _git(engine, "status", "--porcelain").stdout.strip()
    assert status == "", f"working tree not clean after rollback: {status!r}"
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"


def test_being_ahead_of_the_newest_release_is_not_a_fault(tmp_path, capsys):
    """Chi gira su una pre-release è avanti, non rotto.

    Sulla macchina di sviluppo il battito orario stampava «refusing to
    downgrade ... use the manual recovery runbook» a ogni giro: un allarme
    per una situazione normale. Chiedere esplicitamente una versione più
    vecchia resta un rifiuto, ed è il test qui sopra.
    """
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0
    capsys.readouterr()
    (engine / "VERSION").write_text("99.0.0\n", encoding="utf-8")

    result = updater.main(["--check"], environ=_env(engine))

    captured = capsys.readouterr()
    assert result == 0, "essere avanti non è un guasto"
    assert "refusing" not in captured.err.lower()
    assert "ahead of the newest release" in captured.out


def test_doctor_with_undetermined_checks_does_not_block_update(tmp_path, capsys, monkeypatch):
    """Verifica che doctor con check UNDETERMINED (es. Playwright non attivo) non blocchi l'update.

    In modalità summary (senza --strict), agent-doctor termina con rc=0 quando FAIL=0
    anche se UNDETERMINED > 0 o WARN > 0. L'updater non deve trattarlo come inconsistente.
    """
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_commands(args, **kwargs):
        if args == entry + ["doctor", "--summary"]:
            return subprocess.CompletedProcess(
                args,
                0,
                "FAIL=0 OK=33 WARN=2 UNDETERMINED=1\n",
                "",
            )
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", fake_commands)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    output = capsys.readouterr().out
    assert "doctor reports no failures" in output


def test_a_commit_made_during_the_update_is_never_reset_away(tmp_path, capsys, monkeypatch):
    """The lock is released before apply: a commit someone makes on the engine
    meanwhile must survive the rollback, in the folder and in the history."""
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    doctor_results = iter(((0, 0), (1, 1)))
    monkeypatch.setattr(updater, "_doctor", lambda *_args, **_kwargs: next(doctor_results))
    real_run = updater._run
    entry = _tree_entry(engine)
    committed = []

    def apply_while_someone_commits(args, **kwargs):
        if args == entry + ["apply"]:
            if not committed:
                (engine / "LOCAL-NOTE.md").write_text("work in progress\n", encoding="utf-8")
                _git(engine, "add", "LOCAL-NOTE.md")
                _git(engine, "commit", "-q", "-m", "local work")
                committed.append(_git(engine, "rev-parse", "HEAD").stdout.strip())
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", apply_while_someone_commits)
    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert (engine / "LOCAL-NOTE.md").read_text(encoding="utf-8") == "work in progress\n"
    assert _git(engine, "log", "-1", "--format=%s").stdout.strip() == "local work"
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0"
    assert "Rolled back to v0.1.0" in capsys.readouterr().err


def test_an_interrupt_during_apply_rolls_the_engine_back(tmp_path, monkeypatch):
    """MUST-14: un Ctrl+C dopo l'inizio del merge non deve lasciare il
    motore a metà. L'interruzione esce con un esito e il repo torna al
    commit che c'era prima."""
    origin, engine = _upgrade_fixture(tmp_path)
    updater = _load_updater()
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    real_run = updater._run
    fired: list[list[str]] = []

    def interrupt_once(args, **kwargs):
        if "apply" in args and not fired:
            fired.append(args)
            raise KeyboardInterrupt
        return real_run(args, **kwargs)

    monkeypatch.setattr(updater, "_run", interrupt_once)
    try:
        code = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))
    except KeyboardInterrupt:  # il difetto: usciva senza rollback
        code = None
    assert code not in (None, 0), "l'interruzione deve uscire con un esito, non propagarsi"
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before


def test_a_deployed_stack_is_rebuilt_before_the_final_doctor(tmp_path, capsys, monkeypatch):
    """The doctor measures the deployed commit, so the rebuild cannot come after it.

    An update that moved `03-INFRA/deploy/` must leave the container on the new
    code *before* the summary that counts failures, or the machine rolls itself
    back for the one change it just made.
    """
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    order = []
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_run(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    def fake_doctor(*_args, **_kwargs):
        order.append("doctor")
        return (0, 0)

    def fake_redeploy(**_kwargs):
        order.append("redeploy")
        return ["vault-mcp"]

    monkeypatch.setattr(updater, "_run", fake_run)
    monkeypatch.setattr(updater, "_doctor", fake_doctor)
    monkeypatch.setattr(updater, "_redeploy_stacks", fake_redeploy)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 0
    assert order == ["doctor", "redeploy", "doctor"]


def test_a_failed_stack_rebuild_rolls_the_engine_back(tmp_path, capsys, monkeypatch):
    """A server never stays half-new: the engine goes back with its container."""
    from nexgen_core.deploy.vault_mcp import DeployError

    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    previous = _git(engine, "rev-parse", "HEAD").stdout.strip()
    real_run = updater._run
    entry = _tree_entry(engine)

    def fake_run(args, **kwargs):
        if args == entry + ["apply"]:
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    def explode(**_kwargs):
        raise DeployError("the build failed: docker refused")

    monkeypatch.setattr(updater, "_run", fake_run)
    monkeypatch.setattr(updater, "_redeploy_stacks", explode)
    monkeypatch.setattr(updater, "_doctor", lambda *_a, **_k: (0, 0))

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine))

    assert result == 1
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == previous
    assert "a deployed stack did not rebuild" in capsys.readouterr().err
