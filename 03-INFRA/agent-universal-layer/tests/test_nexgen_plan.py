"""Il piano unificato: preview di un apply, senza scrivere e senza rete.

Una regola per test: il piano che dice "non scrivo" deve poter girare su una
snapshot del filesystem che non cambia. Tutto il resto (drift rilevato,
exit code, provenance JSON) è comportamento osservabile della stessa
funzione che il preview e il dump condividono.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import engine as engine_cli  # noqa: E402
from nexgen_core.plan import SyncPlan, build_sync_plan  # noqa: E402


def _declare_one_skill(sandbox) -> None:
    """Un manifest che dichiara una skill che la sandbox non ha materializzato."""
    manifest = sandbox.skills_dir / "skills.manifest.yaml"
    manifest.write_text(
        "skills:\n"
        "  fake-skill-a:\n"
        "    origin: vault\n"
        "    targets: [claude, codex]\n",
        encoding="utf-8",
    )


def test_drift_is_reported_as_a_planned_action(sandbox):
    _declare_one_skill(sandbox)

    plan = build_sync_plan()

    assert plan.drift
    assert any("[skills]" in action for action in plan.planned_actions)


def test_the_plan_writes_nothing_at_all(sandbox):
    _declare_one_skill(sandbox)
    before = sandbox.tree_snapshot()

    build_sync_plan()

    after = sandbox.tree_snapshot()
    assert before == after, "il piano ha mutato qualcosa nella sandbox"


def test_the_human_view_prints_no_drift_when_nothing_is_planned(sandbox, monkeypatch, capsys):
    """Un piano senza azioni stampato come allineato (la sandbox nuda di
    per sé dipende dalla macchina: qui il caso allineato è costruito)."""
    empty = SyncPlan(
        engine_version="test", vault=str(sandbox.vault),
        branch=None, commit=None,
    )
    monkeypatch.setattr("nexgen_core.plan.build_sync_plan", lambda *a, **k: empty)

    assert engine_cli.cmd_plan(SimpleNamespace(check=True, json=False)) == 0
    out = capsys.readouterr().out
    assert "DRIFT" not in out


def test_check_makes_drift_exit_non_zero(sandbox, capsys):
    _declare_one_skill(sandbox)

    assert engine_cli.cmd_plan(SimpleNamespace(check=True, json=False)) == 1
    # senza --check lo stesso drift è solo visibile: exit 0
    assert engine_cli.cmd_plan(SimpleNamespace(check=False, json=False)) == 0
    out = capsys.readouterr().out
    assert "DRIFT" in out


def test_the_json_dump_carries_provenance(sandbox, capsys):
    _declare_one_skill(sandbox)

    assert engine_cli.cmd_plan(SimpleNamespace(check=False, json=True)) == 0
    payload = json.loads(capsys.readouterr().out)

    for key in ("engine_version", "vault", "branch", "commit", "drift", "planned_actions"):
        assert key in payload
    assert payload["drift"] is True
    assert isinstance(payload["planned_actions"], list)


def test_sync_dry_run_is_the_same_plan_and_applies_nothing(sandbox, capsys):
    _declare_one_skill(sandbox)
    before = sandbox.tree_snapshot()

    # `nexgen sync --dry-run` raggiunge lo stesso oggetto: DRIFT visibile, exit 0
    assert engine_cli.cmd_sync(SimpleNamespace(dry_run=True, check=False, json=False)) == 0
    out = capsys.readouterr().out
    assert "DRIFT" in out
    assert sandbox.tree_snapshot() == before


def test_the_git_probe_stays_offline(sandbox, monkeypatch):
    """Nessun fetch: un piano tocca il repository solo in lettura locale."""
    import subprocess

    calls: list[list[str]] = []
    real_run = subprocess.run

    def spy(cmd, *args, **kwargs):
        if cmd[:2] == ["git", "-C"]:
            calls.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", spy)

    build_sync_plan()

    for cmd in calls:
        assert "fetch" not in cmd, f"il piano ha eseguito {cmd}"


def test_the_plan_declares_what_it_cannot_see(sandbox):
    plan = build_sync_plan()

    assert plan.not_checked, "i limiti del piano vanno dichiarati, non taciuti"


# --- Seguiti della revisione (2026-08-28) ---

def test_a_never_launched_cli_with_expected_servers_is_drift(sandbox):
    """«Non lanciato mai» non significa «niente da fare»: l'apply creerebbe
    la config. Il piano lo dichiara come azione prevista, --check esce 1."""
    _declare_one_skill(sandbox)
    sandbox.mcp_dir.joinpath("manifest.yaml").write_text(
        "schema_version: 1\n"
        "servers:\n"
        "  atteso:\n"
        "    transport: stdio\n"
        "    command: echo\n"
        "    tier: core\n"
        "    targets: [claude]\n",
        encoding="utf-8",
    )
    (sandbox.home / ".claude.json").unlink(missing_ok=True)

    plan = build_sync_plan()
    actions = "\n".join(plan.planned_actions)
    assert "would create" in actions
    assert engine_cli.cmd_plan(SimpleNamespace(check=True, json=False)) == 1


def test_a_probe_that_cannot_run_is_drift_not_silence(sandbox, monkeypatch):
    """Se la stessa sonda muore durante il piano, l'apply muore nello stesso
    punto: il piano dice il motivo invece di stampare un verde falso."""
    def exploding_probe():
        raise RuntimeError("boomed")

    monkeypatch.setattr(
        "nexgen_core.checks.mcp_render_checks.check_mcp_configs_rendered",
        exploding_probe,
    )

    plan = build_sync_plan()
    assert plan.drift
    assert any("render currently fails" in a for a in plan.planned_actions)


def test_undetermined_probes_are_declared_not_hidden(sandbox, monkeypatch):
    """UNDETERMINED non è né drift né allineato: finisce in not_checked."""
    import nexgen_core.checks.mcp_render_checks as mcp_render_checks
    from nexgen_core.report import CheckOutcome, Severity

    monkeypatch.setattr(
        mcp_render_checks, "check_mcp_configs_rendered",
        lambda *a, **k: CheckOutcome(id="mcp.rendered_configs", severity=Severity.UNDETERMINED, message="indeterminato di prova"),
    )

    plan = build_sync_plan()
    assert any("[mcp] indeterminato di prova" in line for line in plan.not_checked)
    assert not any("indeterminato di prova" in a for a in plan.planned_actions)


def test_warnings_are_never_filed_as_aligned(sandbox, monkeypatch):
    """WARN with a remedy is drift apply would fix; without one it needs the user."""
    import nexgen_core.checks.mcp_manifest_checks as mcp_manifest_checks
    import nexgen_core.checks.mcp_render_checks as mcp_render_checks
    from nexgen_core.report import CheckOutcome, Severity

    monkeypatch.setattr(
        mcp_render_checks, "check_mcp_content_drift",
        lambda *a, **k: CheckOutcome(id="mcp.rendered_content", severity=Severity.WARN, message="deriva riparabile", remedy=lambda: True),
    )
    monkeypatch.setattr(
        mcp_manifest_checks, "check_mcp_unresolved_refs",
        lambda *a, **k: CheckOutcome(id="mcp.unresolved_refs", severity=Severity.WARN, message="segreto da collegare"),
    )

    plan = build_sync_plan()
    assert any("deriva riparabile" in a for a in plan.planned_actions)
    assert any("segreto da collegare" in a for a in plan.needs_attention)
    assert not any("deriva riparabile" in line or "segreto da collegare" in line for line in plan.in_sync)


def test_plan_human_output_survives_a_cp850_console(sandbox, monkeypatch, capsys):
    """Lo stdout non UTF-8 di Windows (codepage 850/1252 o output rediretto)
    non codifica U+2192: se il piano umano lo emette, `nexgen plan` muore
    di UnicodeEncodeError (visto in v2.15.0)."""
    import nexgen_core.checks.mcp_render_checks as mcp_render_checks
    from nexgen_core.report import CheckOutcome, Severity

    monkeypatch.setattr(
        mcp_render_checks, "check_mcp_content_drift",
        lambda *a, **k: CheckOutcome(
            id="mcp.rendered_content", severity=Severity.WARN,
            message="deriva riparabile", action="esegui apply",
            remedy=lambda: True),
    )

    engine_cli.cmd_plan(SimpleNamespace(check=False, json=False))

    out = capsys.readouterr().out
    assert "deriva riparabile" in out
    out.encode("cp850")


def test_plan_declares_missing_save_reminder_events_for_antigravity(sandbox, monkeypatch):
    for module in ("claude", "codex", "opencode"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.antigravity.shutil.which", lambda name: f"/fake/{name}")
    # Started once: before that there is nowhere to hook and the plan says nothing about it.
    (Path.home() / ".gemini" / "antigravity-cli" / "conversations").mkdir(parents=True, exist_ok=True)

    plan = build_sync_plan()

    assert any("antigravity" in line and "PreCompact" in line and "SessionStart" in line and "--conversation" in line for line in plan.not_checked)
    assert not any("antigravity" in line and "PreCompact" in line for line in plan.planned_actions)
