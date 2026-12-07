"""Una macchina seminata dalla 3.4.0 si aggiorna: le due skill council non la fanno tornare indietro.

La 3.4.0 dichiarava `nexgen-council` e `vault-council` come skill di origine motore e copiava quel manifest nel
Vault, quindi ogni installazione da zero le nomina ancora. Questo motore ha cancellato le due cartelle: il
collegamento in `~/.agents/skill-library` punta nel vuoto, le viste continuano a dire all'agente di eseguire un
verbo che non esiste, tre controlli del doctor diventano BROKEN, e `nexgen-update` annulla il merge appena fatto.

Qui si guida il vero updater su un clone e una home finti seminati come li lasciava la 3.4.0, e si contano i
FAIL veri dei quattro controlli delle skill prima e dopo: la macchina deve arrivare in fondo, senza rollback, e
senza più né collegamenti pendenti né viste di quelle due skill. Niente rete, niente catalogo vero, nessuna
scrittura fuori da `tmp_path`.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.checks.skill_checks import (  # noqa: E402
    check_engine_starter_views,
    check_skill_library_symlinks,
    check_skills_manifest_semantics,
    check_skills_not_materialized,
)
from nexgen_core.report import Severity  # noqa: E402
from nexgen_core.skill_sources import make_link_or_copy  # noqa: E402
from nexgen_core.skills import SkillMaterializer  # noqa: E402

SCRIPT = SCRIPTS_DIR / "nexgen_core" / "updater.py"

#: Quello che la 3.4.0 copiava nel Vault: due skill di origine motore che il motore non spedisce più.
MANIFEST_3_4_0 = """\
skills:
  nexgen-council:
    origin: engine
    exposure: core
    targets: [claude]
  vault-council:
    origin: engine
    exposure: manual
    targets: [claude]
  own-skill:
    origin: vault
    exposure: manual
    targets: [claude]
"""

#: Le skill del motore nella 3.4.0; in 4.0 restano solo quelle del Vault.
ENGINE_SKILLS_3_4_0 = ("nexgen-council", "vault-council")

_FIXTURE_ENTRY = (
    '"""Fixture command entry: never the real CLI."""\n'
    "import sys\n"
    "verbs = sys.argv[1:]\n"
    "if verbs[:2] == ['doctor', '--summary']:\n"
    "    print('FAIL=0 OK=1 WARN=0 UNDETERMINED=0')\n"
    "elif verbs[:1] == ['apply']:\n"
    "    pass\n"
    "else:\n"
    "    print(f'fixture entry: unknown verbs {verbs}', file=sys.stderr)\n"
    "    sys.exit(2)\n"
)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "nexgen update test",
        "GIT_AUTHOR_EMAIL": "nexgen-update-test-identity",
        "GIT_COMMITTER_NAME": "nexgen update test",
        "GIT_COMMITTER_EMAIL": "nexgen-update-test-identity",
    }
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env)


def _skills_dir(root: Path) -> Path:
    return Path(root) / "03-INFRA" / "agent-universal-layer" / "skills"


def _write_release(repo: Path, version: str, *, engine_skills: bool) -> None:
    """One engine tree: the manifest a 3.4.0 machine carries, and which skill folders exist in it."""
    (repo / "03-INFRA").mkdir(parents=True, exist_ok=True)
    (repo / "03-INFRA" / ".gitkeep").touch()
    (repo / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    (repo / "CHANGELOG.md").write_text(f"## [{version}] - 2026-12-01\n\n### Changed\n\n- Release {version}.\n",
                                       encoding="utf-8")
    skills = _skills_dir(repo)
    skills.mkdir(parents=True, exist_ok=True)
    (skills / "skills.manifest.yaml").write_text(MANIFEST_3_4_0, encoding="utf-8")
    (skills / "own-skill").mkdir(parents=True, exist_ok=True)
    (skills / "own-skill" / "SKILL.md").write_text("# own-skill\n", encoding="utf-8")
    for name in ENGINE_SKILLS_3_4_0:
        folder = skills / name
        if engine_skills:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
        elif folder.is_dir():
            shutil.rmtree(folder)
    entry = repo / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(_FIXTURE_ENTRY, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", f"release v{version}")
    _git(repo, "tag", f"v{version}")


def _upgrade_fixture(tmp_path: Path) -> Path:
    """A clone at 0.1.0 (the 3.4.0 tree), with 0.2.0 published as this engine."""
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-b", "main")
    _write_release(origin, "0.1.0", engine_skills=True)
    engine = tmp_path / "engine"
    _git(tmp_path, "clone", str(origin), str(engine))
    _write_release(origin, "0.2.0", engine_skills=False)
    return engine


def _seed_home(home: Path, engine: Path) -> None:
    """The library entries and the CLI views a 3.4.0 sync left: the engine's own materializer builds them.

    On a machine that may not create a symlink the engine writes a copy instead (its documented fallback), so this
    seed is the real shape of the machine it runs on rather than a hand-built one.
    """
    SkillMaterializer(vault_data=engine, engine_root=engine / "03-INFRA", home=home).materialize(apply=True)


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_from_3_4_0", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _bare_checks(vault: Path, home: Path) -> list:
    return [
        check_skill_library_symlinks(home),
        check_skills_not_materialized(vault, home),
        check_engine_starter_views(vault, home),
        check_skills_manifest_semantics(vault, home),
    ]


def _broken_count(vault: Path, home: Path) -> int:
    return sum(1 for outcome in _bare_checks(vault, home)
               if outcome is not None and outcome.severity is Severity.BROKEN)


def _env(engine: Path, home: Path) -> dict[str, str]:
    return {
        **os.environ,
        "AGENT_ENGINE_ROOT": str(engine / "03-INFRA"),
        "AGENT_VAULT_DATA": str(engine),
        "AGENT_STATE_DIR": str(engine.parent / "state"),
        "HOME": str(home),
        "USERPROFILE": str(home),
    }


def test_an_update_from_a_3_4_0_home_finishes_and_takes_the_retired_skills_with_it(tmp_path, monkeypatch, capsys):
    updater = _load_updater()
    engine = _upgrade_fixture(tmp_path)
    home = tmp_path / "home"
    _seed_home(home, engine)
    # The checks resolve the engine the way the doctor does: from the installed machine.
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(engine / "03-INFRA"))
    assert _broken_count(engine, home) == 0, "la 3.4.0 era sana: il difetto nasce dall'aggiornamento"

    real_run = updater._run
    entry = [sys.executable, str(engine / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py")]
    counts: list[int] = []

    def fake_run(args, **kwargs):
        if args == entry + ["apply"]:
            # The merged tree's own sync: the same object the guard drives, on this fake home and vault.
            SkillMaterializer(vault_data=engine, engine_root=engine / "03-INFRA", home=home).materialize(apply=True)
            return subprocess.CompletedProcess(args, 0, "", "")
        return real_run(args, **kwargs)

    def fake_doctor(_entry, *, data_repo):
        count = _broken_count(data_repo, home)
        counts.append(count)
        return count, 1 if count else 0

    monkeypatch.setattr(updater, "_run", fake_run)
    monkeypatch.setattr(updater, "_doctor", fake_doctor)

    result = updater.main(["--yes", "--allow-unverified"], environ=_env(engine, home))

    assert result == 0, capsys.readouterr().err
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0", "il merge è stato annullato"
    assert counts == [0, 0], f"l'aggiornamento ha introdotto FAIL nuovi: {counts}"
    library = home / ".agents" / "skill-library"
    for name in ENGINE_SKILLS_3_4_0:
        # A copy (the fallback on a machine that may not symlink) is left in place by design: the link that would
        # dangle is what must be gone, and here it is the shape the engine itself wrote.
        assert not (library / name).is_symlink(), f"collegamento pendente rimasto: {name}"
        for view in (home / ".claude" / "skills", home / ".agents" / "skills"):
            assert not os.path.lexists(view / name), f"vista rimasta in {view}: {name}"
    assert (library / "own-skill" / "SKILL.md").is_file(), "una skill del Vault non si tocca"


def test_a_link_that_points_outside_the_engine_is_never_taken_away(tmp_path):
    """Solo le skill di origine motore che il motore non spedisce: un collegamento a una cartella altrui resta."""
    vault = tmp_path / "vault"
    manifest = _skills_dir(vault) / "skills.manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        "skills:\n  nexgen-council:\n    origin: engine\n    exposure: core\n    targets: [claude]\n",
        encoding="utf-8",
    )
    engine = tmp_path / "engine"
    (_skills_dir(engine)).mkdir(parents=True)
    elsewhere = tmp_path / "someone-elses" / "nexgen-council"
    elsewhere.mkdir(parents=True)
    (elsewhere / "SKILL.md").write_text("# their own\n", encoding="utf-8")
    home = tmp_path / "home"
    library = home / ".agents" / "skill-library"
    library.mkdir(parents=True)
    make_link_or_copy(elsewhere, library / "nexgen-council")

    SkillMaterializer(vault_data=vault, engine_root=engine / "03-INFRA", home=home).materialize(apply=True)

    assert (library / "nexgen-council" / "SKILL.md").read_text(encoding="utf-8") == "# their own\n"


def test_an_engine_skill_the_engine_still_ships_is_left_alone(tmp_path, monkeypatch):
    """Il ritiro vale per una skill che il motore non spedisce più, non per ogni voce di origine motore."""
    vault = tmp_path / "vault"
    manifest = _skills_dir(vault) / "skills.manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        "skills:\n  shipped:\n    origin: engine\n    exposure: core\n    targets: [claude]\n",
        encoding="utf-8",
    )
    engine = tmp_path / "engine"
    shipped = _skills_dir(engine) / "shipped"
    shipped.mkdir(parents=True)
    (shipped / "SKILL.md").write_text("# shipped\n", encoding="utf-8")
    home = tmp_path / "home"
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(engine / "03-INFRA"))

    SkillMaterializer(vault_data=vault, engine_root=engine / "03-INFRA", home=home).materialize(apply=True)

    assert (home / ".agents" / "skill-library" / "shipped" / "SKILL.md").is_file()
    assert (home / ".claude" / "skills" / "shipped" / "SKILL.md").is_file()
    assert _broken_count(vault, home) == 0
