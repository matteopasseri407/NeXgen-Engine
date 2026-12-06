"""DSH's user-global instruction file: the first file of its user-global chain.

The harness loads `$DSH_HOME/AGENTS.md`, then `$DSH_AGENTS_HOME/AGENTS.md`
(`~/.agents/AGENTS.md`), before the project's own chain, and budgets each chain
separately (`@deepseek-ai/dsh-agent-instructions`, read from the shipped app
44.7.0 on 2026-12-06; 44.7.0 is the app's own version, not this engine's). Without
the first file a DSH session starts from no policy at all, while every other
runtime here reads the canonical bootstrap through its own pointer.

What is pinned here, and tested:

- the engine links that file and nothing else reads it: a second sync after the
  canonical file changed needs no action, because the link follows the change;
- when the host cannot create a symlink, the sync says so and leaves NOTHING
  behind. A copy would be a regular file indistinguishable from the person's own
  instructions, so the next cycle would treat it as theirs and the policy would
  freeze at the first sync;
- a real file that is already there is the person's user-global instructions (or
  the private identity layer's derivative): untouched, reported, and still there
  after the next canonical change;
- a machine without the harness gets no `~/.dsh`;
- the doctor's installed signal is the adapter's, not a PATH lookup: the Windows
  installer never puts `dsh` on the PATH.
"""
from __future__ import annotations

import errno
from pathlib import Path

import pytest

from nexgen_core.checks.dsh_instructions import check_dsh_instructions
from nexgen_core.guard import GuardRunner
from nexgen_core.report import Severity


@pytest.fixture(autouse=True)
def _no_dsh_on_path(tmp_path, monkeypatch):
    """The host's own launcher decides nothing: only the footprint in the sandbox home does."""
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


@pytest.fixture(autouse=True)
def _english_source_messages(monkeypatch):
    """The strings matched here are the English source, on every host.

    A test that reads the actions' text must not pass or fail because the machine
    is set to Italian: the source string is the message, and the translation is a
    separate catalog the last test in this file checks on purpose.
    """
    from nexgen_core import i18n

    monkeypatch.setattr(i18n, "_language", "en")


def _canon(sandbox, text: str = "# Canonical rules\n") -> Path:
    """The canonical bootstrap the pointer has to reach."""
    canon = sandbox.ul / "instructions" / "AGENTS.md"
    canon.parent.mkdir(parents=True, exist_ok=True)
    canon.write_text(text, encoding="utf-8")
    return canon


def _install_harness(sandbox) -> Path:
    """The footprint the app leaves on first launch, inside the sandbox home."""
    marker = sandbox.home / ".dsh" / ".anonymous-user-id"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("anon-1\n", encoding="utf-8")
    return sandbox.home / ".dsh" / "AGENTS.md"


def _dsh_outcomes(sandbox) -> list:
    """The doctor outcome about DSH's pointer, as a list so the tests read the same way."""
    outcome = check_dsh_instructions(sandbox.vault, sandbox.home)
    return [] if outcome is None else [outcome]


def _align(sandbox) -> list[str]:
    return GuardRunner(vault_data=sandbox.vault, home=sandbox.home).align_instructions()


def _dsh_actions(actions: list[str], target: Path, label: str = "dsh") -> list[str]:
    """The action lines about DSH: the pointer's path, or its label."""
    return [action for action in actions if str(target) in action or action.startswith(label)]


def test_an_installed_harness_gets_a_link_and_reads_the_canonical_file(sandbox):
    canon = _canon(sandbox)
    target = _install_harness(sandbox)

    actions = _align(sandbox)

    assert target.is_symlink(), "a copy could never follow the canonical file"
    assert target.resolve() == canon.resolve()
    assert target.read_bytes() == canon.read_bytes()
    assert _dsh_actions(actions, target)


def test_a_second_sync_follows_a_changed_canonical_file_without_writing_again(sandbox):
    """The link is the whole mechanism: a canonical edit needs no second write."""
    _canon(sandbox)
    target = _install_harness(sandbox)
    _align(sandbox)

    canon = _canon(sandbox, "# Canonical rules, second edition\n")
    second = _align(sandbox)

    assert _dsh_actions(second, target) == []
    assert target.read_text(encoding="utf-8") == "# Canonical rules, second edition\n"
    assert target.resolve() == canon.resolve()


def test_without_symlink_privilege_it_reports_and_leaves_no_stale_copy(sandbox, monkeypatch):
    """The first review's defect: a copy fallback froze the policy at the first sync.

    A host that cannot create the link must be told so twice, and the file that
    would silently stop following the canonical rules must never exist.
    """
    def refuse(link, target):
        raise OSError(errno.EPERM, "symlink privilege is unavailable")

    monkeypatch.setattr("nexgen_core.files.publish_symlink", refuse)
    _canon(sandbox)
    target = _install_harness(sandbox)

    first = _align(sandbox)

    assert not target.exists() and not target.is_symlink(), "no copy, no link: nothing that could go stale"
    assert any(str(target) in action for action in first), first

    _canon(sandbox, "# Canonical rules, second edition\n")
    second = _align(sandbox)

    assert not target.exists() and not target.is_symlink()
    assert any(str(target) in action for action in second), "a persistent refusal must stay visible"


def test_a_real_user_global_file_is_left_alone_across_a_canonical_change(sandbox):
    """`~/.dsh/AGENTS.md` is user scope: the person's own lines, or the identity layer's."""
    _canon(sandbox)
    target = _install_harness(sandbox)
    target.write_text("# le mie regole\n", encoding="utf-8")

    first = _align(sandbox)
    _canon(sandbox, "# Canonical rules, second edition\n")
    second = _align(sandbox)

    assert target.read_text(encoding="utf-8") == "# le mie regole\n"
    assert not target.is_symlink()
    assert list((sandbox.home / ".dsh").glob("AGENTS.md.pre-*")) == []
    assert _dsh_actions(first, target)
    assert _dsh_actions(second, target)


def test_a_machine_without_the_harness_gets_no_dsh_home(sandbox):
    _canon(sandbox)

    _align(sandbox)

    assert not (sandbox.home / ".dsh").exists()


def test_the_doctor_reports_the_pointer_only_for_an_installed_harness(sandbox):
    canon = _canon(sandbox)
    assert _dsh_outcomes(sandbox) == [], "a CLI that is not installed reads nothing: not a fault"

    target = _install_harness(sandbox)
    reported = _dsh_outcomes(sandbox)
    assert len(reported) == 1
    assert reported[0].severity == Severity.BROKEN

    target.symlink_to(canon)
    aligned = _dsh_outcomes(sandbox)
    assert len(aligned) == 1
    assert aligned[0].severity == Severity.OK, aligned[0].message


def test_the_doctor_calls_a_real_file_the_persons_and_never_a_fault(sandbox):
    """The engine never writes a regular file there, so one is not a broken pointer."""
    _canon(sandbox)
    target = _install_harness(sandbox)
    target.write_text("# le mie regole\n", encoding="utf-8")

    reported = _dsh_outcomes(sandbox)

    assert len(reported) == 1
    assert reported[0].severity == Severity.WARN, reported[0].message
    assert reported[0].action and "agent-sync apply" in reported[0].action


def test_nexgen_info_censuses_the_dsh_file_it_writes(sandbox):
    """The inventory must name the file the guard writes, or it reports every machine wrong."""
    from nexgen_core.tools.info import _bootstrap_targets, _instruction_state

    canon = _canon(sandbox)
    target = _install_harness(sandbox)

    rows = {label: (path, kind) for label, path, kind in _bootstrap_targets(sandbox.home)}
    assert rows["dsh"][0] == target
    assert _instruction_state(target, rows["dsh"][1], sandbox.vault) == "absent"

    target.symlink_to(canon)
    assert _instruction_state(target, rows["dsh"][1], sandbox.vault) == f"link -> {target.resolve()}"


def test_the_read_limit_binds_the_dsh_chain_on_a_machine_without_a_path_launcher(sandbox):
    """A pointer nobody measures is a truncation nobody reports: 65,536 bytes per DSH chain."""
    from nexgen_core.checks.instruction_limits_checks import check_bootstrap_reader_limits

    _canon(sandbox)
    assert check_bootstrap_reader_limits(sandbox.vault, sandbox.home) is None, (
        "no harness reads a bootstrap here, so nothing binds it"
    )

    target = _install_harness(sandbox)
    target.symlink_to(sandbox.ul / "instructions" / "AGENTS.md")
    outcome = check_bootstrap_reader_limits(sandbox.vault, sandbox.home)

    assert outcome is not None
    assert "DeepSeek harness 65536" in (outcome.detail or ""), outcome.detail


def test_the_warnings_render_in_the_readers_language(sandbox, monkeypatch):
    """The catalog is keyed by the exact English source, placeholders included.

    A key whose placeholder differs from its source string is never looked up, so
    the message falls back to English forever: a translation nothing renders is a
    translation nobody has. These two lines are what a person with a real file at
    the pointer actually reads, so they are the ones pinned in Italian.
    """
    from nexgen_core import i18n

    monkeypatch.setattr(i18n, "_language", "it")
    _canon(sandbox)
    target = _install_harness(sandbox)
    target.write_text("# le mie regole\n", encoding="utf-8")

    reported = _dsh_outcomes(sandbox)

    assert len(reported) == 1
    assert "istruzioni user-global" in reported[0].message, reported[0].message
    assert "Sposta altrove" in (reported[0].action or ""), reported[0].action
