"""`doctor --fix` on a Vault seeded by 3.4.0: the engine skills born since then are added to its manifest."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import manifest_repairs  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.engine_skill_declarations import check_engine_skills_declared  # noqa: E402
from nexgen_core.config import load_skills_manifest  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402

ENGINE = SCRIPTS_DIR.parent
NEW = {"nexgen-working-style", "nexgen-orchestrate", "nexgen-browser-and-web", "nexgen-layer-sync",
       "vault-write-rules", "nexgen-secrets", "nexgen-n8n", "nexgen-firecrawl"}
OLD = """\
# my manifest
skills:

  nexgen-doctor:
    origin: engine
    targets: [claude]   # only here

  my-own:
    origin: vault
    targets: [codex]

# the end
"""


def _vault(tmp_path: Path, text: str = OLD) -> tuple[Path, Path]:
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes(text.encode("utf-8"))
    return vault, manifest


def test_the_missing_engine_skills_are_added_and_every_existing_line_stays(tmp_path: Path) -> None:
    vault, manifest = _vault(tmp_path)

    done = manifest_repairs.add_missing_engine_skills(vault, ENGINE, dry_run=False)

    added = {item["added"] for item in done}
    assert NEW <= added and "nexgen-doctor" not in added
    text = manifest.read_text(encoding="utf-8")
    kept = OLD.split("\n# the end")[0]
    assert text.startswith(kept) and text.endswith("# the end\n")
    declared = load_skills_manifest(manifest)["skills"]
    example = load_skills_manifest(ENGINE / "agent-universal-layer" / "skills" / "skills.manifest.yaml.example")["skills"]
    assert {name: declared[name] for name in added} == {name: example[name] for name in added}
    assert declared["nexgen-doctor"]["targets"] == ["claude"] and "my-own" in declared
    assert manifest_repairs.add_missing_engine_skills(vault, ENGINE, dry_run=False) == []
    assert check_engine_skills_declared(vault, ENGINE).severity is Severity.OK


def test_the_preview_lists_them_writes_nothing_and_the_warning_names_the_command(tmp_path: Path) -> None:
    vault, manifest = _vault(tmp_path)
    before = manifest.read_bytes()

    planned = manifest_repairs.add_missing_engine_skills(vault, ENGINE, dry_run=True)

    assert NEW <= {item["added"] for item in planned}
    assert manifest.read_bytes() == before and list(manifest.parent.iterdir()) == [manifest]
    outcome = check_engine_skills_declared(vault, ENGINE)
    assert outcome.severity is Severity.WARN
    assert "nexgen-secrets" in outcome.message and "nexgen doctor --fix" in outcome.action


def test_a_crlf_manifest_stays_crlf(tmp_path: Path) -> None:
    vault, manifest = _vault(tmp_path, OLD.replace("\n", "\r\n"))

    assert manifest_repairs.add_missing_engine_skills(vault, ENGINE, dry_run=False)

    raw = manifest.read_bytes()
    plain = raw.replace(b"\r\n", b"")
    assert b"\n" not in plain and b"\r" not in plain
    assert NEW <= set(load_skills_manifest(manifest)["skills"])


def test_an_lf_manifest_stays_lf(tmp_path: Path) -> None:
    vault, manifest = _vault(tmp_path)

    assert manifest_repairs.add_missing_engine_skills(vault, ENGINE, dry_run=False)

    assert b"\r" not in manifest.read_bytes()
