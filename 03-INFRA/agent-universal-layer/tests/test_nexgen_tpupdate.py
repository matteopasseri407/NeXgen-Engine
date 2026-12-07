"""`nexgen skills update` / `nexgen mcp update` at the core: what moves, what waits, what an approval may not lift.

Offline: pins are fake, upstream answers come from a fake watch, and the guardian is the real one (npm
verdicts are pure; the git ones read repositories built in a temporary folder).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.xdist_group("serial")

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core import thirdparty_summary as summary  # noqa: E402
from nexgen_core.depwatch import PinFinding  # noqa: E402
from nexgen_core.thirdparty_update import run_update  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


MCP_DIR = ("03-INFRA", "agent-universal-layer", "mcp")
SKILLS_DIR = ("03-INFRA", "agent-universal-layer", "skills")


def _vault(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    mcp, skills = vault.joinpath(*MCP_DIR), vault.joinpath(*SKILLS_DIR)
    mcp.mkdir(parents=True)
    skills.mkdir(parents=True)
    (mcp / "manifest.yaml").write_text(
        "schema_version: 1\nservers:\n"
        "  small:\n    command: npx\n    args: [\"-y\", \"small-pkg@1.0.0\"]\n    targets: [claude]\n"
        "  big:\n    command: npx\n    args: [\"-y\", \"big-pkg@1.0.0\"]\n    targets: [claude]\n"
        "  current:\n    command: npx\n    args: [\"-y\", \"cur-pkg@2.0.0\"]\n    targets: [claude]\n",
        encoding="utf-8")
    (skills / "skills.manifest.yaml").write_text("schema_version: 1\nskills: {}\n", encoding="utf-8")
    return vault


def _mcp_text(vault: Path) -> str:
    return vault.joinpath(*MCP_DIR, "manifest.yaml").read_text(encoding="utf-8")


def _finding(server: str, package: str, pinned: str, upstream: str, **extra) -> PinFinding:
    return PinFinding(kind="npm-version", what=f"MCP server '{server}' (npm {package})", pinned=pinned,
                      upstream=upstream, stale=pinned != upstream, **extra)


def _watch(*findings: PinFinding):
    return lambda **_kw: SimpleNamespace(findings=list(findings))


NPM = (_finding("small", "small-pkg", "1.0.0", "1.0.1"),      # patch: batch
       _finding("big", "big-pkg", "1.0.0", "1.1.0"),          # minor: hold
       _finding("current", "cur-pkg", "2.0.0", "2.0.0"))      # nothing new


def _run(tmp_path: Path, vault: Path, **kw) -> dict:
    kw.setdefault("watch", _watch(*NPM))
    kw.setdefault("sync", False)
    return run_update(scope="mcp", home=tmp_path / "home", vault_data=vault, state_dir=tmp_path / "state", **kw)


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_check_writes_nothing_anywhere_and_still_says_what_is_pending(tmp_path: Path):
    vault = _vault(tmp_path)
    (tmp_path / "state").mkdir()
    before = _tree(tmp_path)
    run = _run(tmp_path, vault, check=True)
    assert _tree(tmp_path) == before
    assert run["updated"] == []
    assert {w["name"]: w["tier"] for w in run["waiting"]} == {"small": "batch", "big": "hold"}
    small = next(w for w in run["waiting"] if w["name"] == "small")
    assert small["command"] == "nexgen mcp update small"
    assert run["unchanged"] == 1


def test_update_applies_what_the_guardian_cleared_and_leaves_a_hold_alone(tmp_path: Path):
    vault = _vault(tmp_path)
    run = _run(tmp_path, vault)
    assert [(u["name"], u["from"], u["to"]) for u in run["updated"]] == [("small", "1.0.0", "1.0.1")]
    text = _mcp_text(vault)
    assert "small-pkg@1.0.1" in text and "big-pkg@1.0.0" in text and "big-pkg@1.1.0" not in text
    big = run["waiting"][0]
    assert big["name"] == "big" and big["tier"] == "hold" and big["approvable"] is True
    assert big["command"] == "nexgen mcp update --approve big"
    assert run["ok"] is True
    assert summary.read_state(tmp_path / "state")["last"]["updated"][0]["name"] == "small"


def test_a_held_item_moves_with_an_approval_that_says_who_and_when(tmp_path: Path):
    vault = _vault(tmp_path)
    run = _run(tmp_path, vault, approve=("big",), by="Giulia", now=1234.0)
    by_name = {u["name"]: u for u in run["updated"]}
    assert set(by_name) == {"small", "big"}
    assert by_name["big"]["approved_by"] == "Giulia" and by_name["big"]["approved_at"] == 1234.0
    assert "approved_by" not in by_name["small"]
    assert "big-pkg@1.1.0" in _mcp_text(vault)
    assert run["waiting"] == []


def test_names_limit_the_run(tmp_path: Path):
    vault = _vault(tmp_path)
    run = _run(tmp_path, vault, names=("big",))
    assert run["updated"] == [] and [w["name"] for w in run["waiting"]] == ["big"]
    assert "small-pkg@1.0.0" in _mcp_text(vault)


def test_an_unknown_name_is_an_error_not_an_empty_success(tmp_path: Path):
    vault = _vault(tmp_path)
    with pytest.raises(ValueError, match="nope"):
        _run(tmp_path, vault, approve=("nope",))
    assert "small-pkg@1.0.0" in _mcp_text(vault)


def test_what_the_publisher_withdrew_is_listed_with_what_to_do(tmp_path: Path):
    vault = _vault(tmp_path)
    withdrawn = _finding("current", "cur-pkg", "2.0.0", "2.0.0", deprecated="use the new name")
    run = _run(tmp_path, vault, check=True, watch=_watch(withdrawn))
    assert run["retired"][0]["name"] == "current" and run["retired"][0]["publisher_says"] == "use the new name"
    assert "mcp/manifest.yaml" in run["retired"][0]["todo"]
    assert run["unchanged"] == 0


def test_a_run_that_changes_nothing_writes_no_state_after_the_first(tmp_path: Path):
    vault = _vault(tmp_path)
    _run(tmp_path, vault)
    path = summary.state_path(tmp_path / "state")
    before = path.read_bytes()
    _run(tmp_path, vault, watch=_watch(_finding("small", "small-pkg", "1.0.1", "1.0.1"),
                                        _finding("big", "big-pkg", "1.0.0", "1.1.0")))
    assert path.read_bytes() == before


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@localhost",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@localhost"}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


def _skill_vault(tmp_path: Path, pin: str) -> Path:
    vault = _vault(tmp_path)
    vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").write_text(
        "schema_version: 1\nskills:\n  demo:\n    origin: github\n    repo: o/r\n"
        f"    commit: {pin}\n    targets: [claude]\n", encoding="utf-8")
    return vault


def _skill_finding(repo: Path, pin: str, head: str) -> PinFinding:
    return PinFinding(kind="git-commit", what=f"skill 'demo' (github {repo})", pinned=pin, upstream=head, stale=True)


def _upstream(tmp_path: Path, change) -> tuple[Path, str, str]:
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "pinned")
    pin = _git(repo, "rev-parse", "HEAD")
    change(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "update")
    return repo, pin, _git(repo, "rev-parse", "HEAD")


def _skills_run(tmp_path: Path, vault: Path, finding: PinFinding, **kw) -> dict:
    return run_update(scope="skill", home=tmp_path / "home", vault_data=vault, state_dir=tmp_path / "state",
                      sync=False, watch=_watch(finding), **kw)


def _touch_existing_script_and_prose(repo: Path) -> None:
    (repo / "SKILL.md").write_text("# demo\n\nmore\n", encoding="utf-8")


def test_a_prose_change_is_applied_for_a_skill(tmp_path: Path):
    repo, pin, head = _upstream(tmp_path, _touch_existing_script_and_prose)
    vault = _skill_vault(tmp_path, pin)
    run = _skills_run(tmp_path, vault, _skill_finding(repo, pin, head))
    assert [u["name"] for u in run["updated"]] == ["demo"]
    assert head in vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").read_text(encoding="utf-8")


def _add_script(repo: Path) -> None:
    (repo / "run.py").write_text("print('x')\n", encoding="utf-8")


def test_a_new_script_stays_refused_even_with_an_approval(tmp_path: Path):
    repo, pin, head = _upstream(tmp_path, _add_script)
    vault = _skill_vault(tmp_path, pin)
    before = vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").read_text(encoding="utf-8")
    run = _skills_run(tmp_path, vault, _skill_finding(repo, pin, head), approve=("demo",))
    assert run["updated"] == []
    refused = run["waiting"][0]
    assert refused["refused"] is True and refused["approvable"] is False
    assert "approval cannot lift" in refused["reason"] and "new script added" in refused["reason"]
    assert vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").read_text(encoding="utf-8") == before


def test_rewritten_history_stays_refused_even_with_an_approval(tmp_path: Path):
    repo, pin, _head = _upstream(tmp_path, _touch_existing_script_and_prose)
    _git(repo, "checkout", "--orphan", "hijack")
    (repo / "SKILL.md").write_text("# replaced\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "unrelated")
    head = _git(repo, "rev-parse", "HEAD")
    vault = _skill_vault(tmp_path, pin)
    run = _skills_run(tmp_path, vault, _skill_finding(repo, pin, head), approve=("demo",))
    assert run["updated"] == [] and run["waiting"][0]["refused"] is True
    assert pin in vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").read_text(encoding="utf-8")


def _touch_a_script_that_exists(repo: Path) -> None:
    (repo / "tool.mjs").write_text("// v2\n", encoding="utf-8")


def test_a_touched_non_prose_file_waits_and_moves_with_an_approval(tmp_path: Path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    (repo / "tool.mjs").write_text("// v1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "pinned")
    pin = _git(repo, "rev-parse", "HEAD")
    _touch_a_script_that_exists(repo)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "update")
    head = _git(repo, "rev-parse", "HEAD")
    vault = _skill_vault(tmp_path, pin)
    finding = _skill_finding(repo, pin, head)

    waiting = _skills_run(tmp_path, vault, finding)
    assert waiting["updated"] == [] and waiting["waiting"][0]["command"] == "nexgen skills update --approve demo"
    approved = _skills_run(tmp_path, vault, finding, approve=("demo",), by="Marco")
    assert approved["updated"][0]["approved_by"] == "Marco"
    assert head in vault.joinpath(*SKILLS_DIR, "skills.manifest.yaml").read_text(encoding="utf-8")


def test_nothing_in_the_run_reads_the_keyboard(tmp_path: Path, monkeypatch):
    vault = _vault(tmp_path)

    class _Closed:
        def read(self, *_a):
            raise AssertionError("stdin was read")

        readline = read

    monkeypatch.setattr(sys, "stdin", _Closed())
    monkeypatch.setattr("builtins.input", lambda *_a: (_ for _ in ()).throw(AssertionError("input() was called")))
    run = _run(tmp_path, vault, approve=("big",))
    assert len(run["updated"]) == 2


def test_a_clone_that_may_only_read_is_not_written(tmp_path: Path, monkeypatch):
    import nexgen_core.thirdparty_update as update_mod

    vault = _vault(tmp_path)
    monkeypatch.setattr(update_mod, "readonly_reason", lambda *_a, **_k: "the server role owns this machine")
    with pytest.raises(RuntimeError, match="server role"):
        _run(tmp_path, vault)
    assert "small-pkg@1.0.0" in _mcp_text(vault)
    assert _run(tmp_path, vault, check=True)["updated"] == []  # looking is always allowed


def _photographs(*shots: dict):
    queue = list(shots)
    return lambda: queue.pop(0)


def test_a_doctor_check_that_gets_worse_puts_every_pin_back(tmp_path: Path):
    vault = _vault(tmp_path)
    before = _mcp_text(vault)
    run = _run(tmp_path, vault, snapshot=_photographs({"mcp.rendered_content": "ok", "skills.manifest": "ok"},
                                                      {"mcp.rendered_content": "broken", "skills.manifest": "ok"}))
    assert _mcp_text(vault) == before
    assert run["updated"] == [] and run["ok"] is False
    assert run["rolled_back"][0]["name"] == "small"
    assert "mcp.rendered_content" in run["rolled_back"][0]["reason"]
    assert not list(vault.joinpath(*MCP_DIR).glob("*.bak-*-pre")), "no stray photographs of the manifest are left"


def test_what_was_put_back_is_not_retried_every_hour_but_an_approval_retries_it(tmp_path: Path):
    vault = _vault(tmp_path)
    worse = _photographs({"a": "ok"}, {"a": "broken"})
    _run(tmp_path, vault, snapshot=worse)
    again = _run(tmp_path, vault, snapshot=_photographs({"a": "ok"}, {"a": "ok"}))
    assert again["updated"] == [] and "small-pkg@1.0.0" in _mcp_text(vault)
    small = next(w for w in again["waiting"] if w["name"] == "small")
    assert "put back" in small["reason"] and small["command"] == "nexgen mcp update --approve small"
    retried = _run(tmp_path, vault, approve=("small",), snapshot=_photographs({"a": "ok"}, {"a": "ok"}))
    assert [u["name"] for u in retried["updated"]] == ["small"]


def test_a_check_that_was_already_bad_does_not_block_an_update(tmp_path: Path):
    from nexgen_core.thirdparty_snapshot import worsened

    assert worsened({"a": "warn", "b": "ok"}, {"a": "warn", "b": "ok"}) == []
    assert worsened({"a": "ok"}, {"a": "warn"}) == ["a"]
    assert worsened({"a": "warn"}, {"a": "broken"}) == ["a"]
    assert worsened({"a": "broken"}, {"a": "warn"}) == []
    assert worsened({}, {"new.crashed": "broken"}) == ["new.crashed"]
    vault = _vault(tmp_path)
    run = _run(tmp_path, vault, snapshot=_photographs({"mcp.unresolved_refs": "warn"}, {"mcp.unresolved_refs": "warn"}))
    assert [u["name"] for u in run["updated"]] == ["small"]


def test_the_doctor_photograph_reads_only_skill_and_mcp_checks(tmp_path: Path):
    from nexgen_core.thirdparty_snapshot import take

    vault = _vault(tmp_path)
    shot = take(tmp_path / "home", vault, tmp_path / "state")
    assert shot and all(check.startswith(("mcp.", "skills.")) for check in shot)
    assert set(shot.values()) <= {"ok", "warn", "broken", "undetermined"}


def test_a_put_back_also_regenerates_the_configurations_from_the_old_pins(tmp_path: Path, monkeypatch):
    import nexgen_core.thirdparty_bump as bump_mod
    import nexgen_core.thirdparty_update as update_mod

    vault = _vault(tmp_path)
    before = _mcp_text(vault)
    rendered: list[tuple] = []
    monkeypatch.setattr(bump_mod, "_rematerialize", lambda *a, **k: [])
    monkeypatch.setattr(update_mod, "_rematerialize", lambda v, h, skills, mcp: rendered.append((skills, mcp)) or [])
    run = _run(tmp_path, vault, sync=True, verify=lambda names: [],
               snapshot=_photographs({"a": "ok"}, {"a": "broken"}))
    assert _mcp_text(vault) == before and run["rolled_back"][0]["name"] == "small"
    assert rendered == [(True, True)]


def _undo(tmp_path: Path, vault: Path, *names: str, **kw) -> dict:
    from nexgen_core.thirdparty_undo import run_undo

    return run_undo(scope="mcp", names=names, home=tmp_path / "home", vault_data=vault,
                    state_dir=tmp_path / "state", sync=False, **kw)


def test_undo_brings_an_item_back_to_the_version_the_state_file_remembers(tmp_path: Path):
    vault = _vault(tmp_path)
    original = _mcp_text(vault)
    _run(tmp_path, vault)
    assert "small-pkg@1.0.1" in _mcp_text(vault)
    run = _undo(tmp_path, vault, "small")
    assert _mcp_text(vault) == original
    entry = run["updated"][0]
    assert (entry["name"], entry["from"], entry["to"], entry["undo"]) == ("small", "1.0.1", "1.0.0", True)
    # The watch still says 1.0.1 is newest: it must not undo the undo at the next beat.
    again = _run(tmp_path, vault)
    assert again["updated"] == [] and "small-pkg@1.0.0" in _mcp_text(vault)
    small = next(w for w in again["waiting"] if w["name"] == "small")
    assert small["command"] == "nexgen mcp update --approve small"


def test_undo_of_an_item_that_never_moved_says_so(tmp_path: Path):
    vault = _vault(tmp_path)
    with pytest.raises(ValueError, match="small"):
        _undo(tmp_path, vault, "small")


def test_undo_does_not_overwrite_a_pin_a_person_moved_since(tmp_path: Path):
    vault = _vault(tmp_path)
    _run(tmp_path, vault)
    path = vault.joinpath(*MCP_DIR, "manifest.yaml")
    path.write_text(path.read_text(encoding="utf-8").replace("small-pkg@1.0.1", "small-pkg@1.0.5"), encoding="utf-8")
    run = _undo(tmp_path, vault, "small")
    assert run["ok"] is False and run["updated"] == []
    assert "small-pkg@1.0.5" in _mcp_text(vault)


def _publisher(result: tuple[bool, str]):
    calls: list[tuple] = []

    def publish(vault: Path, files: list[Path], message: str) -> tuple[bool, str]:
        calls.append((vault, [f.name for f in files], message))
        return result

    return publish, calls


def test_a_successful_update_is_published_for_the_other_machines(tmp_path: Path):
    vault = _vault(tmp_path)
    publish, calls = _publisher((True, ""))
    run = _run(tmp_path, vault, publish=publish)
    assert run["published"] is True and run["notes"] == []
    assert len(calls) == 1 and calls[0][1] == ["skills.manifest.yaml", "manifest.yaml"]
    assert "small" in calls[0][2]


def test_a_failed_publication_keeps_the_update_and_says_how_to_finish(tmp_path: Path):
    vault = _vault(tmp_path)
    publish, _calls = _publisher((False, "origin/main moved during publication"))
    run = _run(tmp_path, vault, publish=publish)
    assert [u["name"] for u in run["updated"]] == ["small"] and "small-pkg@1.0.1" in _mcp_text(vault)
    assert run["published"] is False and run["ok"] is True
    assert "nexgen vault push" in run["notes"][0] and "moved during publication" in run["notes"][0]


def test_publication_can_be_switched_off_with_one_setting(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("NEXGEN_THIRDPARTY_PUBLISH", "0")
    vault = _vault(tmp_path)
    publish, calls = _publisher((True, ""))
    run = _run(tmp_path, vault, publish=publish)
    assert calls == [] and run["published"] is False and "NEXGEN_THIRDPARTY_PUBLISH" in run["notes"][0]


def test_nothing_updated_means_nothing_to_publish(tmp_path: Path):
    vault = _vault(tmp_path)
    publish, calls = _publisher((True, ""))
    run = _run(tmp_path, vault, publish=publish, check=True)
    assert calls == [] and run["published"] is False and run["notes"] == []


def _vault_with_remote(tmp_path: Path, remote: Path | None) -> Path:
    vault = _vault(tmp_path)
    _git(vault, "init", "-b", "main")
    _git(vault, "config", "user.name", "Test")
    _git(vault, "config", "user.email", "test@localhost")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-m", "base")
    if remote is not None:
        _git(tmp_path, "init", "--bare", "-b", "main", str(remote))
        _git(vault, "remote", "add", "origin", str(remote))
        _git(vault, "push", "-u", "origin", "main")
    return vault


def _sandbox_env(monkeypatch, tmp_path: Path, vault: Path) -> None:
    for name, value in (("AGENT_STATE_DIR", tmp_path / "state"), ("AGENT_VAULT_DATA", vault),
                        ("KNOWLEDGE_VAULT_PATH", vault)):
        monkeypatch.setenv(name, str(value))
    for name in ("KNOWLEDGE_VAULT_REMOTE", "KNOWLEDGE_VAULT_MIRRORS", "KNOWLEDGE_VAULT_BRANCH"):
        monkeypatch.delenv(name, raising=False)


def test_the_real_publication_reaches_a_remote(tmp_path: Path, monkeypatch):
    remote = tmp_path / "remote.git"
    vault = _vault_with_remote(tmp_path, remote)
    _sandbox_env(monkeypatch, tmp_path, vault)
    run = _run(tmp_path, vault)
    assert run["published"] is True, run["notes"]
    assert _git(remote, "rev-parse", "main") == _git(vault, "rev-parse", "HEAD")
    assert "small-pkg@1.0.1" in _git(remote, "show", "main:03-INFRA/agent-universal-layer/mcp/manifest.yaml")


def test_the_real_publication_without_a_reachable_remote_is_false_with_a_remedy(tmp_path: Path, monkeypatch):
    vault = _vault_with_remote(tmp_path, None)
    _git(vault, "remote", "add", "origin", str(tmp_path / "does-not-exist.git"))
    _sandbox_env(monkeypatch, tmp_path, vault)
    run = _run(tmp_path, vault)
    assert run["published"] is False and [u["name"] for u in run["updated"]] == ["small"]
    assert "nexgen vault push" in run["notes"][0]


def test_a_foreign_unpublished_commit_stops_the_publication(tmp_path: Path, monkeypatch):
    remote = tmp_path / "remote.git"
    vault = _vault_with_remote(tmp_path, remote)
    (vault / "note.md").write_text("mine, not reviewed\n", encoding="utf-8")
    _git(vault, "add", "note.md")
    _git(vault, "commit", "-m", "someone else's work")
    before = _git(remote, "rev-parse", "main")
    _sandbox_env(monkeypatch, tmp_path, vault)
    run = _run(tmp_path, vault)
    assert run["published"] is False and [u["name"] for u in run["updated"]] == ["small"]
    assert "other commits not published yet" in run["notes"][0] and "nexgen vault push" in run["notes"][0]
    assert _git(remote, "rev-parse", "main") == before
    assert "small-pkg@1.0.1" in (vault / "03-INFRA/agent-universal-layer/mcp/manifest.yaml").read_text(encoding="utf-8")


def test_a_remote_that_is_ahead_stops_the_publication(tmp_path: Path, monkeypatch):
    remote = tmp_path / "remote.git"
    vault = _vault_with_remote(tmp_path, remote)
    other = tmp_path / "other"
    _git(tmp_path, "clone", str(remote), str(other))
    _git(other, "config", "user.name", "Other")
    _git(other, "config", "user.email", "other@localhost")
    (other / "far.md").write_text("from another machine\n", encoding="utf-8")
    _git(other, "add", "far.md")
    _git(other, "commit", "-m", "elsewhere")
    _git(other, "push", "origin", "main")
    before = _git(remote, "rev-parse", "main")
    _sandbox_env(monkeypatch, tmp_path, vault)
    run = _run(tmp_path, vault)
    assert run["published"] is False and [u["name"] for u in run["updated"]] == ["small"]
    assert "remote has commits" in run["notes"][0] and "nexgen vault push" in run["notes"][0]
    assert _git(remote, "rev-parse", "main") == before
