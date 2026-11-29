"""`agy` compacts only when it is told at which point, and no plugin release says it.

The `google-antigravity-cli` plugin declares `ownsNativeCompaction: true`, so OpenClaw
runs no summarizer of its own for those sessions and applies no ceiling. On 2026-11-29
a conversation reached 1.138.469 input tokens against a 1.000.000 window, the provider
refused the request, and the gateway called it a timeout.

`agy` 1.5.20 does compact by itself; the point is set by `AGY_CLI_AUTO_COMPACT_OVERRIDE`
and accepts a share, a token count, or a K/M shorthand. These tests pin the three things
that were missing: the value the setup writes, the forms `agy` understands, and the
doctor line that notices when the value is gone or never landing.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.openclaw import agy_compaction_env  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.openclaw.doctor_agy import COMPACTION_CHECK_ID, check_local_agy  # noqa: E402
from nexgen_core.openclaw.setup_service_env import write_gateway_service_env  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402

ENV_KEY = agy_compaction_env.ENV_KEY

#: A file that drives the local CLI. `local_agy_backend` reads the backend ids the file
#: names in `plugins.entries`, `plugins.allow`, the model table and the auth profiles.
AGY_CONFIG = {"plugins": {"entries": {"google-antigravity-cli": {}}}}

#: A file whose only backend is Claude Code: nothing here runs `agy`.
OTHER_CONFIG = {"plugins": {"entries": {"claude-cli": {}}}}


@dataclass
class FakeSetup:
    """The fields the environment writer reads, and the words it says."""

    state_dir: Path
    env: dict[str, str]
    config_path: Path
    said: list[str]

    def out(self, line: str) -> None:
        self.said.append(line)


def _setup(tmp_path: Path) -> FakeSetup:
    state = tmp_path / ".openclaw"
    state.mkdir()
    config = state / "openclaw.json"
    config.write_text("{}", encoding="utf-8")
    return FakeSetup(state_dir=state, env={}, config_path=config, said=[])


def _compaction_outcome(tmp_path: Path, config: dict):
    outcomes = check_local_agy(
        config, state_dir=tmp_path, home=None, which=lambda _name: "/usr/bin/agy"
    )
    found = [outcome for outcome in outcomes if outcome.id == COMPACTION_CHECK_ID]
    assert len(found) == 1, outcomes
    return found[0]


def test_a_file_that_drives_agy_needs_the_override():
    assert agy_compaction_env.needed(AGY_CONFIG) is True
    assert agy_compaction_env.environment(AGY_CONFIG) == {ENV_KEY: "80%"}


def test_a_file_that_never_names_agy_gets_no_override():
    assert agy_compaction_env.needed(OTHER_CONFIG) is False
    assert agy_compaction_env.environment(OTHER_CONFIG) == {}


@pytest.mark.parametrize("value", ["80%", " 80% ", '"80%"', "100%", "0.5M", "800K", "700000"])
def test_the_forms_agy_documents_are_accepted(value):
    assert agy_compaction_env.valid(value) is True


@pytest.mark.parametrize("value", [None, "", "   ", "bogus", "0%", "0", "-5%", "101%", "K", "M", "%"])
def test_a_value_agy_would_ignore_is_refused(value):
    assert agy_compaction_env.valid(value) is False


def test_the_setup_writes_the_override_into_the_gateway_environment(tmp_path):
    """The gateway's `.env` is where OpenClaw reads its variables, on every platform."""
    setup = _setup(tmp_path)

    write_gateway_service_env(setup, AGY_CONFIG)

    written = (setup.state_dir / ".env").read_text(encoding="utf-8")
    assert f'{ENV_KEY}="80%"' in written


def test_the_override_is_not_written_for_a_file_without_agy(tmp_path):
    setup = _setup(tmp_path)

    write_gateway_service_env(setup, OTHER_CONFIG)

    written = (setup.state_dir / ".env").read_text(encoding="utf-8")
    assert ENV_KEY not in written


def test_the_doctor_notices_the_override_is_missing(tmp_path):
    outcome = _compaction_outcome(tmp_path, AGY_CONFIG)

    assert outcome.severity is Severity.WARN
    assert ENV_KEY in outcome.message
    assert "nexgen openclaw setup" in (outcome.action or "")


def test_the_doctor_accepts_the_value_the_setup_writes(tmp_path):
    (tmp_path / ".env").write_text(f'{ENV_KEY}="80%"\n', encoding="utf-8")

    outcome = _compaction_outcome(tmp_path, AGY_CONFIG)

    assert outcome.severity is Severity.OK
    assert "80%" in outcome.message


def test_the_doctor_refuses_a_value_agy_ignores(tmp_path):
    (tmp_path / ".env").write_text(f'{ENV_KEY}="quando serve"\n', encoding="utf-8")

    outcome = _compaction_outcome(tmp_path, AGY_CONFIG)

    assert outcome.severity is Severity.WARN
    assert "quando serve" in outcome.message
