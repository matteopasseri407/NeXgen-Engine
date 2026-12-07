"""An existing Vault keeps its own AGENTS.md: the doctor says when the engine ships a rule it lacks.

The engine never rewrites the person's AGENTS.md. A Vault cloned before a rule existed carries an
older copy of both the text and `required-rules.txt`, so `bootstrap.rules_guard` stays green; this
second check names the shipped rules that copy does not have, and the remedy.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.checks.security_checks import check_engine_rules_newer  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402
from nexgen_core.tools.required_rules import DEFAULT_RULES, load_signatures  # noqa: E402

_INSTR = Path("agent-universal-layer") / "instructions"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _setup(tmp_path: Path, vault_agents: str, vault_rules: str, engine_rules: str) -> tuple[Path, Path]:
    vault, engine = tmp_path / "vault", tmp_path / "engine"
    _write(vault / "03-INFRA" / _INSTR / "AGENTS.md", vault_agents)
    _write(vault / "03-INFRA" / _INSTR / "required-rules.txt", vault_rules)
    _write(engine / _INSTR / "required-rules.txt", engine_rules)
    return vault, engine


def test_the_shipped_save_rules_are_signatures() -> None:
    signatures = load_signatures(DEFAULT_RULES)
    assert "Save without being asked" in signatures
    assert "Fix what it contradicts" in signatures


def test_an_old_vault_copy_is_told_which_rules_it_lacks(tmp_path: Path) -> None:
    vault, engine = _setup(tmp_path, "Rule One\n", "Rule One\n", "Rule One\nSave without being asked\n")
    outcome = check_engine_rules_newer(vault, engine)
    assert outcome.severity is Severity.WARN
    assert "Save without being asked" in outcome.detail
    assert "AGENTS.md" in outcome.action


def test_a_vault_that_has_the_rules_is_quiet(tmp_path: Path) -> None:
    vault, engine = _setup(
        tmp_path, "Rule One\nSave without being asked\n", "Rule One\n", "Rule One\nSave without being asked\n",
    )
    assert check_engine_rules_newer(vault, engine).severity is Severity.OK
