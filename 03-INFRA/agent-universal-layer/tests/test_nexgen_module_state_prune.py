"""`modules.state.yaml` non mente per sempre: `doctor --fix` toglie le voci fuori catalogo e dice quali.

Una macchina che aveva dichiarato `council`, `openclaw` o `firecrawl` se le porta dietro dopo la 4.0: il catalogo
non li nomina più, nessuno li legge, e il doctor avvisa a ogni giro. Il file è del Vault e si tocca solo quando
qualcuno lo chiede, cioè con `--fix`; e la riga che dice quali sono usciti deve arrivare a chi legge, non restare
in un log. Le voci di un'altra macchina (`hosts.<altro>`) restano: lì possono venire da un repository esterno che
solo quella macchina elenca.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import doctor as doctor_mod  # noqa: E402
from nexgen_core.checks.module_checks import check_modules_catalog  # noqa: E402
from nexgen_core.modules import current_host, load_state_file, prune_undeclared_modules  # noqa: E402
from nexgen_core.report import Report, Severity  # noqa: E402

CATALOG_YAML = """\
schema_version: 2
modules:
  memory:
    label: Memory
    kind: core
    states: [local, remote]
"""


def _state_file(vault: Path) -> Path:
    return vault / "03-INFRA" / "agent-universal-layer" / "modules.state.yaml"


def _engine_root(tmp_path: Path) -> Path:
    engine = tmp_path / "engine"
    mods = engine / "agent-universal-layer" / "modules"
    mods.mkdir(parents=True)
    (mods / "modules.yaml").write_text(CATALOG_YAML, encoding="utf-8")
    return engine


def _seeded_vault(tmp_path: Path) -> Path:
    """The file a 3.4.0 machine carries: two modules the catalog dropped, one of them this host's."""
    vault = tmp_path / "vault"
    path = _state_file(vault)
    path.parent.mkdir(parents=True)
    path.write_text(
        "schema_version: 2\n"
        "modules:\n"
        "  council: local\n"
        "  memory: local\n"
        "hosts:\n"
        "  another-machine:\n"
        "    modules:\n"
        "      openclaw: absent\n"
        f"  {current_host()}:\n"
        "    modules:\n"
        "      firecrawl: remote\n",
        encoding="utf-8",
    )
    return vault


def test_the_warning_names_what_this_host_declares_and_the_catalog_does_not(tmp_path):
    outcome = check_modules_catalog(_engine_root(tmp_path), _seeded_vault(tmp_path))

    assert outcome.severity is Severity.WARN
    assert "council" in outcome.message and "firecrawl" in outcome.message
    assert "openclaw" not in outcome.message, "quella voce è di un'altra macchina e non riguarda questa"


def test_pruning_removes_the_unknown_entries_and_says_which(tmp_path):
    engine = _engine_root(tmp_path)
    vault = _seeded_vault(tmp_path)

    assert prune_undeclared_modules(vault, engine) == ["council", "firecrawl"]

    assert load_state_file(vault) == {"memory": "local"}
    assert prune_undeclared_modules(vault, engine) == [], "la seconda volta non c'è più niente da togliere"
    assert check_modules_catalog(engine, vault).severity is Severity.OK
    text = _state_file(vault).read_text(encoding="utf-8")
    assert "another-machine" in text and "openclaw" in text, "le voci di un'altra macchina restano"


def test_doctor_fix_prunes_and_says_which_and_a_reading_run_leaves_the_file_alone(tmp_path, monkeypatch):
    engine = _engine_root(tmp_path)
    vault = _seeded_vault(tmp_path)
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=engine,
                            state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod.schedule, "run_in_order", lambda checks, **_kwargs: Report())
    monkeypatch.setattr(doctor_mod.schedule, "run", lambda checks, **_kwargs: Report())

    reading = doc._diagnose(False)
    assert reading.notes == [] and load_state_file(vault)["council"] == "local"

    fixed = doc._diagnose(True)

    assert load_state_file(vault) == {"memory": "local"}
    said = "\n".join(fixed.notes)
    assert "council" in said and "firecrawl" in said


def test_a_state_file_that_cannot_be_read_never_ends_the_fix_run(tmp_path, monkeypatch):
    """Il doctor esiste per descrivere una macchina rotta: un file che non si legge non lo ferma prima del referto."""
    engine = _engine_root(tmp_path)
    vault = tmp_path / "vault"
    _state_file(vault).parent.mkdir(parents=True)
    _state_file(vault).write_text("modules: [unclosed\n", encoding="utf-8")
    doc = doctor_mod.Doctor(vault_data=vault, home=tmp_path / "home", engine_root=engine,
                            state_dir=tmp_path / "state")
    monkeypatch.setattr(doctor_mod.schedule, "run_in_order", lambda checks, **_kwargs: Report())

    report = doc._diagnose(True)

    assert report.notes == []
    assert _state_file(vault).read_text(encoding="utf-8") == "modules: [unclosed\n"


def test_a_note_is_printed_with_the_report_and_not_only_in_the_logs(tmp_path, capsys):
    report = Report()
    report.note("Removed 'council' from modules.state.yaml")

    doctor_mod.render_report(report)

    assert "Removed 'council' from modules.state.yaml" in capsys.readouterr().out
