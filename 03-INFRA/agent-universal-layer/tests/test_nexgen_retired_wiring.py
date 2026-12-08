"""The two lines that hook the retirement into the engine: the sync runs it, the doctor asks its checks."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import doctor_registry, guard, retired_leftovers  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.guard_result import GuardMode  # noqa: E402 - sys.path shim for cloned checkout


def test_an_apply_cycle_ends_with_the_retirement(tmp_path, monkeypatch):
    seen: list[tuple[Path, Path]] = []
    monkeypatch.setattr(retired_leftovers, "retire", lambda home, state, log: seen.append((home, state)))
    runner = guard.GuardRunner(vault_data=tmp_path / "vault", home=tmp_path)
    for name in ("_phase_git", "_phase_preflight", "_phase_liveness"):
        monkeypatch.setattr(runner, name, lambda *args: None)
    monkeypatch.setattr(runner, "_run_phases", lambda *args: [])
    monkeypatch.setattr(guard.browser_mode, "choose_on_upgrade", lambda *args: [])

    runner.run(GuardMode.APPLY)

    assert seen == [(runner.home, runner.state_dir)]


def test_the_doctor_registers_every_leftover_check(tmp_path):
    names: list[str] = []

    class Doc:
        home = vault_data = state_dir = engine_root = tmp_path

    doctor_registry.identity_and_secret_checks(__import__("nexgen_core.doctor", fromlist=["x"]), lambda name, *_: names.append(name), Doc())

    assert {"retired.openclaw", "alerts.channel", "retired.sudo_grant", "retired.claude_plugin",
            "retired.shell_hook", "retired.playwright_wrapper"} <= set(names)
