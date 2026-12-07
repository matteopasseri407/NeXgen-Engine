"""Un nome di skill è un segmento di percorso, non un percorso.

Il manifest è un trust root: l'origine `installer` esegue comandi, quindi chi
può scrivere un nome può già fare di peggio, e un `../` lì dentro è un errore
e non un attacco. Resta il fatto che il ciclo di sync trasforma quel nome in
un percorso: `library_dir / name` e `tdir / name` scrivono una cartella fuori
dalla libreria e fuori dalle viste, e il plugin di Claude la ricopia con lo
stesso nome dentro l'albero generato. `is_safe_skill_name()` esiste già e lo
usano `validate` e `show`: questi test chiedono che lo usi anche chi scrive,
in un punto solo, e che il nome saltato venga nominato invece che ignorato.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.action_notes import is_error  # noqa: E402
from nexgen_core.skills import SkillMaterializer  # noqa: E402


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


#: `../escape` from the skills folder is one level up, inside the layer: the
#: place a traversal actually reaches, and the bytes it would link.
_MANIFEST_WITH_TRAVERSAL = """\
skills:
  "../escape":
    origin: vault
    targets: [claude, opencode]
  buona:
    origin: vault
    targets: [claude]
"""


def _stray_source(vault: Path) -> Path:
    stray = vault / "03-INFRA" / "agent-universal-layer" / "escape"
    stray.mkdir(parents=True, exist_ok=True)
    (stray / "SKILL.md").write_text("# escape\n", encoding="utf-8")
    return stray


def test_a_name_that_traverses_writes_nothing_outside_the_library(tmp_path, monkeypatch):
    """`../escape` non è una cartella dentro la libreria: se il ciclo lo
    accettasse, la skill finirebbe in `~/.agents/escape` e la vista in
    `~/.claude/escape`, cioè due scritture fuori da dove il motore possiede
    lo spazio. Le skill sane dello stesso manifest devono materializzarsi lo
    stesso, e il nome saltato deve comparire come errore, non sparire."""
    vault = _vault_with(tmp_path, _MANIFEST_WITH_TRAVERSAL)
    _stray_source(vault)
    _own_skill(vault, "buona")
    mat = _materializer(tmp_path, vault, monkeypatch)
    home = tmp_path / "home"

    _changes, actions = mat.materialize(apply=True)

    assert not (home / ".agents" / "escape").exists(), "scritto fuori dalla libreria"
    assert not (home / ".claude" / "escape").exists(), "vista scritta fuori dalla cartella delle viste"
    assert not (home / ".agents" / "skill-library" / "escape").exists()
    assert any(is_error(a) and "../escape" in a for a in actions), actions
    assert (mat.library_dir / "buona" / "SKILL.md").is_file(), "la skill sana paga il conto di quella rotta"
