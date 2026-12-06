"""Dichiarata una volta, visibile sempre: su tutti i runtime, e senza ritorni.

"Il manifest descrive la realtà" è facile da rispettare finché il sync non
cancella da solo. Le due condizioni difficili sono altre: che una skill
installata da uno strumento di terze parti non finisca lo stesso dove ogni
runtime la carica da sola, e che una skill dichiarata non perda mai le viste
a prescindere dall'exposure. Senza la seconda, le skill spariscono a ogni
sync (regressione humanizer). Solo uscire dal manifest toglie le viste.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.skills import SkillMaterializer


def _vault_with(tmp_path: Path, manifest: str) -> Path:
    vault = tmp_path / "vault"
    skills_dir = vault / "03-INFRA" / "agent-universal-layer" / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    (skills_dir / "skills.manifest.yaml").write_text(manifest, encoding="utf-8")
    return vault


def _own_skill(vault: Path, name: str) -> Path:
    body = vault / "03-INFRA" / "agent-universal-layer" / "skills" / name
    body.mkdir(parents=True, exist_ok=True)
    (body / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
    return body


def _materializer(tmp_path: Path, vault: Path, monkeypatch) -> SkillMaterializer:
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    return SkillMaterializer(vault_data=vault, home=tmp_path / "home")


def test_a_declared_skill_reaches_the_runtimes_it_names_whatever_the_exposure(tmp_path, monkeypatch):
    """Regressione humanizer: una skill dichiarata viene sincronizzata nei
    target che nomina a prescindere dall'exposure. L'exposure non decide
    più la discovery: solo il manifest (dichiarata sì/no) e i targets."""
    for exposure in ("manual", "lazy"):
        vault = _vault_with(
            tmp_path,
            f"skills:\n  presente:\n    origin: vault\n    exposure: {exposure}\n",
        )
        _own_skill(vault, "presente")
        mat = _materializer(tmp_path, vault, monkeypatch)

        mat.materialize(apply=True)

        assert (mat.library_dir / "presente").exists(), "deve stare nella libreria"
        for directory in (mat.claude_dir, mat.active_dir, mat.opencode_native_dir):
            assert (directory / "presente").exists(), (
                f"exposure {exposure}: dichiarata ma assente in {directory}"
            )


def test_eager_reaches_only_the_runtimes_it_names(tmp_path, monkeypatch):
    vault = _vault_with(
        tmp_path,
        "skills:\n  subito:\n    origin: vault\n    exposure: eager\n    targets: [claude]\n",
    )
    _own_skill(vault, "subito")
    mat = _materializer(tmp_path, vault, monkeypatch)

    mat.materialize(apply=True)

    assert (mat.claude_dir / "subito").exists()
    assert not (mat.codex_dir / "subito").exists()
    assert not (mat.opencode_dir / "subito").exists()


def test_a_codex_only_skill_lands_in_both_folders_codex_reads(tmp_path, monkeypatch):
    """Codex legge `~/.codex/skills` — `codex debug prompt-input` lo elenca come
    radice su codex-cli 0.155.1 (15/11/2026) — e l'app Codex/ChatGPT legge la
    cartella condivisa `~/.agents/skills`. La vista va in tutte e due: con la sola
    cartella condivisa il CLI verificato non vedeva più nessuna skill utente."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  solo-codex:\n    origin: vault\n    exposure: manual\n    targets: [codex]\n",
    )
    _own_skill(vault, "solo-codex")
    mat = _materializer(tmp_path, vault, monkeypatch)

    mat.materialize(apply=True)

    assert (mat.active_dir / "solo-codex" / "SKILL.md").is_file(), (
        "la cartella condivisa resta una vista di codex"
    )
    assert (mat.codex_dir / "solo-codex" / "SKILL.md").is_file(), "la radice che codex legge davvero"
    assert not (mat.claude_dir / "solo-codex").exists(), "e nemmeno gli altri runtime"


def test_an_engine_view_left_where_its_runtime_no_longer_looks_is_taken_back(tmp_path, monkeypatch):
    """Una vista che il motore stesso ha lasciato in una cartella che nessun
    runtime dichiarato legge più viene ripresa: la skill ora è solo per claude,
    quindi la copia in `~/.codex/skills` non serve a nessuno."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  trasloca:\n    origin: vault\n    exposure: manual\n    targets: [claude]\n",
    )
    _own_skill(vault, "trasloca")
    mat = _materializer(tmp_path, vault, monkeypatch)
    mat.materialize(apply=True)

    # La forma che il sync lasciava lì: gli stessi byte della libreria.
    legacy = mat.codex_dir / "trasloca"
    legacy.mkdir(parents=True, exist_ok=True)
    (legacy / "SKILL.md").write_text("# trasloca\n", encoding="utf-8")

    _changes, actions = mat.materialize(apply=True)

    assert not legacy.exists(), f"vista vecchia rimasta in ~/.codex/skills: {actions}"
    assert (mat.claude_dir / "trasloca" / "SKILL.md").is_file()


def test_something_else_kept_in_the_old_codex_folder_stays(tmp_path, monkeypatch):
    """La cartella vecchia non è nostra: ciò che il motore non ha creato
    resta dov'è."""
    vault = _vault_with(tmp_path, "skills: {}\n")
    mat = _materializer(tmp_path, vault, monkeypatch)
    stranger = mat.codex_dir / "scritta-a-mano"
    stranger.mkdir(parents=True)
    (stranger / "SKILL.md").write_text("non toccarmi\n", encoding="utf-8")

    mat.materialize(apply=True)

    assert (stranger / "SKILL.md").read_text(encoding="utf-8") == "non toccarmi\n"


def test_the_doctor_finds_a_codex_starter_in_the_shared_folder(tmp_path, monkeypatch):
    """Il doctor cerca la vista di un comando di avvio dove il runtime la
    legge: per codex è `~/.agents/skills`."""
    from nexgen_core.checks.skill_checks import check_engine_starter_views
    from nexgen_core.report import Severity

    vault = _vault_with(
        tmp_path,
        "skills:\n  avvio:\n    origin: engine\n    exposure: core\n    targets: [codex]\n",
    )
    engine = tmp_path / "engine"
    source = engine / "agent-universal-layer" / "skills" / "avvio"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("# avvio\n", encoding="utf-8")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    home = tmp_path / "home"
    mat = SkillMaterializer(vault_data=vault, home=home, engine_root=engine)

    before = check_engine_starter_views(vault, home)
    assert before.severity is Severity.BROKEN

    mat.materialize(apply=True)

    after = check_engine_starter_views(vault, home)
    assert after.severity is Severity.OK, after.message


def test_lowering_the_exposure_keeps_the_views(tmp_path, monkeypatch):
    """Abbassare l'exposure non pota più le viste: solo uscire dal manifest
    le toglie. Prima un passaggio eager->manual cancellava tutto in silenzio."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  ripensata:\n    origin: vault\n    exposure: eager\n    targets: [claude]\n",
    )
    _own_skill(vault, "ripensata")
    mat = _materializer(tmp_path, vault, monkeypatch)
    mat.materialize(apply=True)
    assert (mat.claude_dir / "ripensata").exists()

    (vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml").write_text(
        "skills:\n  ripensata:\n    origin: vault\n    exposure: manual\n    targets: [claude]\n",
        encoding="utf-8",
    )
    mat.materialize(apply=True)

    assert (mat.claude_dir / "ripensata").exists(), (
        "declassata a manual, la vista deve restare"
    )
    assert (mat.library_dir / "ripensata").exists(), "e la skill resta disponibile su richiesta"


def test_a_non_core_skill_survives_repeated_syncs(tmp_path, monkeypatch):
    """Il caso humanizer, blindato: sync, sync ancora, la vista resta.
    La potatura tocca solo skill uscite dal manifest, mai quelle dichiarate."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  humanizer-like:\n    origin: vault\n    exposure: manual\n    targets: [claude, codex, antigravity, opencode]\n",
    )
    _own_skill(vault, "humanizer-like")
    mat = _materializer(tmp_path, vault, monkeypatch)

    mat.materialize(apply=True)
    mat.materialize(apply=True)
    mat.materialize(apply=True)

    for directory in {view for dirs in mat.dirs_by_target.values() for view in dirs}:
        assert (directory / "humanizer-like").exists(), (
            f"dopo tre sync la vista in {directory} è sparita"
        )
    assert (mat.codex_dir / "humanizer-like").exists(), (
        "la cartella che codex legge davvero non deve perdere la vista"
    )


def test_a_skill_dropped_from_the_manifest_loses_its_view(tmp_path, monkeypatch):
    vault = _vault_with(
        tmp_path,
        "skills:\n  passeggera:\n    origin: vault\n    exposure: eager\n    targets: [claude]\n",
    )
    _own_skill(vault, "passeggera")
    mat = _materializer(tmp_path, vault, monkeypatch)
    mat.materialize(apply=True)

    (vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml").write_text(
        "skills: {}\n", encoding="utf-8"
    )
    mat.materialize(apply=True)

    assert not (mat.claude_dir / "passeggera").exists()


def test_something_that_is_not_ours_is_never_removed(tmp_path, monkeypatch):
    """Il sync è additivo: ciò che non ha messo lui, non lo toglie lui."""
    vault = _vault_with(tmp_path, "skills: {}\n")
    mat = _materializer(tmp_path, vault, monkeypatch)
    stranger = mat.claude_dir / "roba-di-qualcun-altro"
    stranger.mkdir(parents=True)
    (stranger / "SKILL.md").write_text("non toccarmi\n", encoding="utf-8")

    mat.materialize(apply=True)

    assert stranger.is_dir() and (stranger / "SKILL.md").is_file()


def test_a_view_edited_by_hand_is_left_alone(tmp_path, monkeypatch):
    """Una copia che ha smesso di combaciare può contenere lavoro di qualcuno."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  toccata:\n    origin: vault\n    exposure: eager\n    targets: [claude]\n",
    )
    _own_skill(vault, "toccata")
    mat = _materializer(tmp_path, vault, monkeypatch)
    mat.materialize(apply=True)

    view = mat.claude_dir / "toccata"
    if view.is_symlink():
        view.unlink()
    view.mkdir(parents=True, exist_ok=True)
    (view / "SKILL.md").write_text("# modificata a mano\n", encoding="utf-8")

    (vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml").write_text(
        "skills: {}\n", encoding="utf-8"
    )
    mat.materialize(apply=True)

    assert view.is_dir(), "una copia divergente non si cancella"
    assert "modificata a mano" in (view / "SKILL.md").read_text(encoding="utf-8")


def test_a_third_party_installer_is_run_and_its_copy_is_taken_out_of_sight(tmp_path, monkeypatch):
    """Il caso che prima non succedeva affatto.

    Un installer con scope globale lascia la sua copia dove ogni runtime la
    trova. Il motore la sposta nella libreria, e da lì crea solo le viste
    dichiarate — che per una skill pigra sono nessuna.
    """
    vault = _vault_with(
        tmp_path,
        "skills:\n"
        "  impeccable:\n"
        "    origin: installer\n"
        '    version: "4.1.1"\n'
        "    exposure: manual\n"
        "    targets: [claude, codex]\n",
    )
    mat = _materializer(tmp_path, vault, monkeypatch)

    # L'installer finto fa quello che fa quello vero: scrive nella cartella
    # da cui Claude scopre le skill da sola.
    dropped = mat.claude_dir / "impeccable"
    installer = tmp_path / "finto-installer.py"
    installer.write_text(
        f'import pathlib; d = pathlib.Path(r"{dropped}"); d.mkdir(parents=True, exist_ok=True); (d / "SKILL.md").write_text("# impeccable\\n", encoding="utf-8")',
        encoding="utf-8",
    )
    entry = mat.load_manifest()["impeccable"]
    entry.install = [sys.executable, str(installer)]
    monkeypatch.setattr(mat, "load_manifest", lambda: {"impeccable": entry})

    _changes, actions = mat.materialize(apply=True)

    assert (mat.library_dir / "impeccable" / "SKILL.md").is_file(), (
        f"l'installer ha girato ma la skill non è nella libreria: {actions}"
    )
    assert dropped.is_symlink() and dropped.resolve() == (mat.library_dir / "impeccable").resolve(), (
        "la copia dell'installer deve diventare vista gestita, non restare directory orfana"
    )
    for directory in (mat.claude_dir, mat.active_dir):
        assert (directory / "impeccable").exists(), (
            f"dichiarata per {directory}, la vista deve esistere a prescindere dall'exposure"
        )


def test_the_installer_is_not_run_again_for_a_version_already_installed(tmp_path, monkeypatch):
    vault = _vault_with(
        tmp_path,
        "skills:\n  fissa:\n    origin: installer\n    version: \"1.0.0\"\n    exposure: manual\n",
    )
    mat = _materializer(tmp_path, vault, monkeypatch)

    counter = tmp_path / "quante-volte"
    installer = tmp_path / "conta.py"
    fissa_dir = mat.claude_dir / "fissa"
    installer.write_text(
        f'import pathlib\n'
        f'c = pathlib.Path(r"{counter}")\n'
        f'c.write_text((c.read_text(encoding="utf-8") if c.is_file() else "") + "x", encoding="utf-8")\n'
        f'f = pathlib.Path(r"{fissa_dir}")\n'
        f'f.mkdir(parents=True, exist_ok=True)\n'
        f'(f / "SKILL.md").write_text("# fissa\\n", encoding="utf-8")\n',
        encoding="utf-8",
    )
    entry = mat.load_manifest()["fissa"]
    entry.install = [sys.executable, str(installer)]
    monkeypatch.setattr(mat, "load_manifest", lambda: {"fissa": entry})

    mat.materialize(apply=True)
    mat.materialize(apply=True)

    assert counter.read_text() == "x", "il pin non è cambiato: l'installer non va rieseguito"


def test_an_installer_skill_without_an_install_command_is_reported_not_ignored(tmp_path, monkeypatch):
    vault = _vault_with(
        tmp_path,
        "skills:\n  monca:\n    origin: installer\n    version: \"1.0.0\"\n",
    )
    mat = _materializer(tmp_path, vault, monkeypatch)

    _changes, actions = mat.materialize(apply=True)

    assert any("monca" in a for a in actions), (
        "una voce che non si può soddisfare deve comparire nel referto, non sparire"
    )


def test_a_github_skill_is_cloned_from_where_it_lives():
    """Il manifest nomina una skill come la scrivono le persone.

    `repo: owner/nome` finiva dritto in `git clone`, che lo leggeva come
    percorso locale e rispondeva che il repository non esiste. Tre skill su
    questa macchina fallivano a ogni allineamento per questo.
    """
    from nexgen_core.skill_sources import clone_url

    assert clone_url("blader/humanizer") == "https://github.com/blader/humanizer.git"
    assert clone_url("  owner/name  ") == "https://github.com/owner/name.git"


def test_a_full_url_is_left_as_written():
    """Chi ha scritto un URL intero intendeva quello."""
    from nexgen_core.skill_sources import clone_url

    for written in (
        "https://github.com/x/y.git",
        "git@github.com:x/y.git",
        "https://gitlab.com/x/y.git",
        "/un/percorso/locale",
    ):
        assert clone_url(written) == written


def test_skill_description_fallback_from_frontmatter(tmp_path, monkeypatch):
    """La descrizione si legge dal frontmatter di SKILL.md quando manca nel manifest."""
    vault = _vault_with(
        tmp_path,
        "skills:\n  descritta:\n    origin: vault\n",
    )
    body = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "descritta"
    body.mkdir(parents=True, exist_ok=True)
    (body / "SKILL.md").write_text(
        "---\nname: descritta\ndescription: Guida speciale per debugging riproducibile.\n---\n# Descritta\n",
        encoding="utf-8",
    )
    mat = _materializer(tmp_path, vault, monkeypatch)
    skills = mat.load_manifest()
    assert skills["descritta"].description == "Guida speciale per debugging riproducibile."


def test_agent_skill_find_searches_both_name_and_description(tmp_path, monkeypatch, capsys):
    """`agent-skill find` deve trovare le skill anche tramite parole chiave nella descrizione."""
    from nexgen_core.skills import main as skills_main

    vault = _vault_with(
        tmp_path,
        "skills:\n  diagnostica:\n    origin: vault\n",
    )
    body = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "diagnostica"
    body.mkdir(parents=True, exist_ok=True)
    (body / "SKILL.md").write_text(
        "---\nname: diagnostica\ndescription: Gestione dei guasti riproducibili e crash intermittenti.\n---\n# Diagnostica\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AGENT_VAULT_DATA", str(vault))
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))

    rc = skills_main(["find", "riproducibili"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "diagnostica" in out
    assert "guasti riproducibili" in out



def _managed_view_setup(tmp_path, monkeypatch, name="demo", targets="[codex]", exposure="eager"):
    vault = _vault_with(
        tmp_path,
        f"skills:\n  {name}:\n    origin: vault\n    exposure: {exposure}\n    targets: {targets}\n",
    )
    _own_skill(vault, name)
    mat = _materializer(tmp_path, vault, monkeypatch)
    mat.materialize(apply=True)  # managed library entry now exists
    return mat


def _real_dir_view(mat: SkillMaterializer, root, name="demo"):
    """Replaces the materialized symlink with a real directory: the legacy
    shape migrate_legacy exists for."""
    view = root / name
    if view.is_symlink() or view.is_file():
        view.unlink()
    view.mkdir(parents=True, exist_ok=True)
    (view / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    return view


def test_migrate_legacy_leaves_the_views_codex_reads_alone(tmp_path, monkeypatch):
    """Codex legge `~/.codex/skills` e la cartella condivisa: una vista in
    entrambe è legittima, quindi `--migrate-legacy` non mette in quarantena
    nessuna delle due."""
    mat = _managed_view_setup(tmp_path, monkeypatch)
    leftover = _real_dir_view(mat, mat.codex_dir)

    actions = mat.migrate_legacy(apply=False)

    assert any("codex/demo" in a and ("kept" in a or "mantenuta" in a) for a in actions), actions
    assert not any("quarantin" in a or "quarantena" in a for a in actions), actions
    assert leftover.is_dir()  # dry run touches nothing
    assert (mat.active_dir / "demo" / "SKILL.md").is_file()


def test_migrate_legacy_quarantines_a_view_for_the_wrong_runtime(tmp_path, monkeypatch):
    mat = _managed_view_setup(tmp_path, monkeypatch, targets="[codex]")
    stray = _real_dir_view(mat, mat.claude_dir)

    actions = mat.migrate_legacy(apply=False)
    assert any("demo" in a and ("quarantined" in a or "quarantena" in a) for a in actions), actions

    moved = mat.migrate_legacy(apply=True)
    assert not stray.exists()
    assert (mat.library_dir / "legacy" / "claude" / "demo" / "SKILL.md").is_file()
    assert any(("quarantined" in a or "quarantena" in a) for a in moved)


def test_migrate_legacy_covers_the_native_opencode_directory(tmp_path, monkeypatch):
    mat = _managed_view_setup(tmp_path, monkeypatch, targets="[opencode]")
    _real_dir_view(mat, mat.opencode_native_dir)

    actions = mat.migrate_legacy(apply=False)
    assert any("demo" in a and ("kept" in a or "mantenuta" in a) for a in actions), actions


# ------------------------------------------------------- the skills Orca installed
# Orca writes its own skills into the same discovery folders (`~/.agents/skills`,
# `~/.claude/skills`, ...) and refreshes them with `orca skills update`. The engine
# must not rename, overwrite, quarantine or report them as its own orphans.


def test_migrate_legacy_leaves_an_orca_skill_where_orca_put_it(tmp_path, monkeypatch):
    mat = _materializer(tmp_path, _vault_with(tmp_path, "skills: {}\n"), monkeypatch)
    orca = _real_dir_view(mat, mat.active_dir, name="orca-cli")
    backups = mat.active_dir / ".orca-skill-backups"
    backups.mkdir(parents=True, exist_ok=True)

    actions = mat.migrate_legacy(apply=True)

    assert orca.is_dir()
    assert (orca / "SKILL.md").is_file()
    assert backups.is_dir()
    assert not any("orca" in action.lower() for action in actions), actions


def test_pruning_keeps_a_view_orca_installed(tmp_path, monkeypatch):
    mat = _materializer(tmp_path, _vault_with(tmp_path, "skills: {}\n"), monkeypatch)
    library = mat.library_dir / "orchestration"
    library.mkdir(parents=True)
    (library / "SKILL.md").write_text("# Orca's\n", encoding="utf-8")
    view = mat.active_dir / "orchestration"
    view.mkdir(parents=True)
    (view / "SKILL.md").write_text("# Orca's\n", encoding="utf-8")  # the copy a Windows machine makes

    mat.materialize(apply=True)

    assert view.is_dir()
    assert (view / "SKILL.md").is_file()


def test_a_foreign_view_is_never_overwritten(tmp_path):
    from nexgen_core.skill_sources import make_link_or_copy

    source = tmp_path / "engine" / "orca-cli"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("# the engine's own\n", encoding="utf-8")
    destination = tmp_path / "skills" / "orca-cli"
    destination.mkdir(parents=True)
    (destination / "SKILL.md").write_text("# Orca's\n", encoding="utf-8")

    assert make_link_or_copy(source, destination) is False
    assert (destination / "SKILL.md").read_text(encoding="utf-8") == "# Orca's\n"


def test_an_orca_skill_in_the_library_is_not_reported_as_an_orphan(tmp_path, monkeypatch):
    from nexgen_core.checks.skill_checks import check_skills_out_of_manifest
    from nexgen_core.report import Severity

    vault = _vault_with(tmp_path, "skills: {}\n")
    mat = _materializer(tmp_path, vault, monkeypatch)
    orca = mat.library_dir / "orca-cli"
    orca.mkdir(parents=True)
    (orca / "SKILL.md").write_text("# Orca's\n", encoding="utf-8")

    outcome = check_skills_out_of_manifest(vault, mat.home)

    assert outcome.severity == Severity.OK
    assert "orca-cli" not in outcome.message
