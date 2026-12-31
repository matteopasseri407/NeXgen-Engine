"""The battery: every command, in both languages, on a machine that is not the real one.

One job: run what a person can type and fail on the defects a single-command test never sees, namely a
`--help` that mixes languages, a `--json` that prints something else than one object, and an option the
parser swallowed. It runs in process on the sandbox home, so the whole sweep stays under a minute.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
REAL_UL = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - after the path shim
from nexgen_core.cli import build_parser  # noqa: E402 - after the path shim
from nexgen_core.cli import main as nexgen_main  # noqa: E402 - after the path shim

#: A word that only one language has. A page in one language holding any of the other's is a mix.
ITALIAN_TELLS = frozenset("il la di che non una della dei nel sono prepara carica cartella aggiorna mostra sola lettura".split())
ENGLISH_TELLS = frozenset("the and with for this that your are is of or".split())

#: Groups the dispatcher hands to another parser before its own: they still have to answer in the language asked.
DELEGATED = (
    ("local",), ("local", "status"), ("local", "use"), ("local", "stop"),
    ("release",), ("release", "ship"), ("release", "check-version"), ("release", "preflight"),
)


def _paths(parser: argparse.ArgumentParser, prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """Every command path the parser declares, groups included."""
    found: list[tuple[str, ...]] = []
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            seen: set[int] = set()
            for name, child in action.choices.items():
                if id(child) in seen:
                    continue  # an alias of a parser already listed
                seen.add(id(child))
                path = (*prefix, name)
                found.append(path)
                found.extend(_paths(child, path))
    return found


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-zà-ù]+", re.sub(r"\S*[\\/]\S*|`[^`]*`|'[^']*'|\w+(?:-\w+)+|--?\w+", " ", text.casefold())))


def _call(argv: list[str], lang: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    i18n.set_language(lang)
    try:
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = nexgen_main(argv)
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else 0
    finally:
        i18n.set_language(None)
    return code, out.getvalue(), err.getvalue()


ALL_PATHS = sorted(set(_paths(build_parser())) | set(DELEGATED))


@pytest.mark.parametrize("path", ALL_PATHS, ids=[" ".join(p) for p in ALL_PATHS])
def test_every_help_page_speaks_one_language(path):
    problems = []
    for lang, foreign, label in (("en", ITALIAN_TELLS, "Italian"), ("it", ENGLISH_TELLS, "English")):
        code, out, err = _call([*path, "--help"], lang)
        assert code == 0, f"'{' '.join(path)} --help' ({lang}) exits {code}: {err.strip()[:200]}"
        assert out.strip(), f"'{' '.join(path)} --help' ({lang}) prints nothing"
        mixed = sorted(_words(out) & foreign)
        if mixed:
            problems.append(f"{lang}: {label} words {mixed}")
    assert not problems, f"'{' '.join(path)} --help' mixes languages: {problems}"


def _json_of(argv: list[str], lang: str = "en") -> tuple[int, dict]:
    """Run a command that was given `--json`: stdout must be exactly one JSON object, whatever the exit code."""
    code, out, err = _call(argv, lang)
    try:
        payload = json.loads(out)
    except ValueError:
        pytest.fail(f"{argv} printed no JSON object on stdout (exit {code}); stdout={out[:200]!r} stderr={err[:200]!r}")
    assert isinstance(payload, dict), f"{argv}: stdout is JSON but not an object"
    return code, payload


@pytest.mark.parametrize("argv", [["plan", "--json"], ["sync", "--json"], ["sync", "--dry-run", "--json"]])
def test_a_missing_vault_is_named_before_git_is_asked(sandbox, monkeypatch, argv):
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(sandbox.home / "no-such-vault"))
    code, payload = _json_of(argv)
    assert code != 0 and payload["ok"] is False
    assert "no-such-vault" in payload["error"] and "does not exist" in payload["error"]
    assert payload["remedy"]


@pytest.mark.parametrize("argv", [["plan", "--json"], ["sync", "--dry-run", "--json"], ["sync", "--json"]])
def test_a_manifest_that_does_not_load_is_an_error_not_a_clean_plan(sandbox, argv):
    (sandbox.mcp_dir / "manifest.yaml").write_text("servers: [unclosed\n", encoding="utf-8")
    code, payload = _json_of(argv)
    assert code != 0 and payload["ok"] is False
    assert "manifest" in payload["error"].lower() and payload["remedy"]


def test_local_without_a_verb_prints_its_page(sandbox):
    code, out, _err = _call(["local"], "en")
    assert code == 0 and "status" in out and "drive-propose" not in out


def test_release_ship_page_is_readable_on_a_machine_that_is_not_a_maintainer(sandbox):
    code, out, err = _call(["release", "ship", "--help"], "en")
    assert code == 0 and "bump" in out and not err.strip()


def _repeat_a_key(sandbox) -> None:
    """Hand-written manifests repeat keys: give `fake-stdio-tool` a second `command:`."""
    path = sandbox.mcp_dir / "manifest.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("    command: fake-cmd\n", "    command: fake-cmd\n    command: fake-cmd-2\n", 1), encoding="utf-8")


def test_the_doctor_names_a_key_repeated_inside_an_entry(sandbox):
    from nexgen_core.checks.manifest_duplicates import check_duplicate_entries
    from nexgen_core.report import Severity

    _repeat_a_key(sandbox)
    i18n.set_language("en")
    try:
        outcome = check_duplicate_entries(sandbox.vault)
    finally:
        i18n.set_language(None)
    assert outcome.severity == Severity.WARN
    assert "fake-stdio-tool.command" in outcome.message and "lines" in outcome.message and outcome.action


@pytest.mark.parametrize("argv", [
    ["mcp", "target", "fake-stdio-tool", "off", "--cli", "codex", "--dry-run", "--json"],
    ["mcp", "remove", "fake-http-api", "--dry-run", "--json"],
])
def test_a_command_that_rewrites_the_manifest_reports_a_repeated_key(sandbox, argv):
    _repeat_a_key(sandbox)
    code, payload = _json_of(argv)
    assert code == 0, payload
    assert any("fake-stdio-tool.command" in note for note in payload["warnings"])


def test_a_second_sync_on_an_aligned_machine_changes_nothing(sandbox, monkeypatch):
    """The cycle used to narrate its phases every time (MCP regenerated, scheduler configured, liveness), so
    `changed` was true forever. Only a file that differs, or a scheduler task that was set up, is announced."""
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "local")
    _json_of(["sync", "--json"], "en")
    _code, second = _json_of(["sync", "--json"], "en")
    narration = ("MCP configurations regenerated", "Startup self-alignment configured", "Liveness recorded")
    assert [a for a in second["actions"] if a.startswith(narration)] == []
    assert second["changed"] is False


@pytest.mark.parametrize("lang", ["en", "it"])
def test_adopting_a_skill_that_does_not_exist_fails(sandbox, lang):
    code, _out, err = _call(["skill", "adopt", "no-such-skill"], lang)
    assert code != 0 and "no-such-skill" in err


def test_doctor_json_summary_is_the_short_object(sandbox):
    code, payload = _json_of(["doctor", "--json", "--summary"])
    assert set(payload) == {"ok", "fail", "passed", "warn", "undetermined", "skipped", "problems"}
    assert isinstance(payload["problems"], list) and code in (0, 1)


def test_a_machine_just_installed_with_init_yes_passes_doctor_strict(tmp_path, monkeypatch, capsys):
    """What does not apply here (systemd on Windows, a space nobody made, a key nobody typed) is skipped."""
    from test_nexgen_clean_machine_path import _AMBIENT_DOCTOR_INPUTS, _clean_env, _fresh_clone

    home = tmp_path / "home"
    home.mkdir()
    vault = _fresh_clone(tmp_path)
    for key, value in _clean_env(home, vault).items():
        monkeypatch.setenv(key, value)
    for name in _AMBIENT_DOCTOR_INPUTS:
        monkeypatch.delenv(name, raising=False)
    from nexgen_core import bootstrap, runtime

    monkeypatch.setattr(runtime, "missing_imports", lambda: [])
    assert bootstrap.main(["--yes", "--json", "--root", str(vault)]) == 0
    capsys.readouterr()
    subprocess.run(
        ["git", "-C", str(vault), "checkout", "--quiet", "-B", "developer"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(vault), "update-ref", "refs/remotes/origin/developer", "HEAD"],
        check=True,
        capture_output=True,
    )
    git_path = shutil.which("git")
    assert git_path is not None, "the clean machine needs Git to verify its checkout"
    # Git for Windows: the folder its installer puts on PATH is `cmd`. The caller's shell may find
    # `mingw64/bin/git.exe` first, and alone on PATH that one crashes while fetching a local remote.
    launcher = next((p / "cmd" for p in Path(git_path).parents if (p / "cmd" / "git.exe").is_file()), None)
    monkeypatch.setenv("PATH", str(launcher or Path(git_path).parent))
    code, out, err = _call(["doctor", "--strict", "--summary"], "en")
    assert code == 0, out + err


def test_init_json_prints_nothing_for_a_person_on_stderr(sandbox, monkeypatch):
    """The text a person would read rides inside the one JSON object; stderr stays empty."""
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "local")
    code, out, err = _call(["init", "--yes", "--json", "--root", str(sandbox.vault)], "it")
    payload = json.loads(out)
    assert err.strip() == "", err
    assert isinstance(payload["text"], list) and payload["text"], "the human text must travel inside the JSON"
    assert code in (0, 1)


#: Read-only commands a person runs often: their output must not mix the two languages either.
OUTPUT_COMMANDS = [
    ["plan"], ["info"], ["inventory"], ["doctor"], ["skill", "list"], ["mcp", "list"], ["mcp", "plan"],
    ["mcp", "add", "probe-server", "--command", "probe-cmd", "--dry-run"], ["thirdparty", "status"],
    ["maintainer", "status"], ["vault", "lifecycle"], ["modules", "list"], ["team", "plan"], ["orca", "plan"],
    ["role"], ["secret", "status"], ["local", "status"], ["sync", "--dry-run"],
    ["secret", "list"], ["secret", "set", "PROBE_KEY", "--dry-run"], ["secret", "remove", "PROBE_KEY", "--dry-run"],
    ["skill", "add", "probe-skill", "--source", "vault", "--dry-run"], ["skill", "remove", "probe-skill", "--dry-run"],
    ["doctor", "--fix", "--dry-run"], ["doctor", "--dry-run"], ["mcp", "target", "probe-server", "--cli", "codex", "off", "--dry-run"],
    ["update", "--check"], ["mcp", "update", "--check"], ["skill", "update", "--check"],
]


def test_the_output_of_every_command_speaks_one_language(sandbox, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "local")
    engine = sandbox.home / ".nexgen-engine" / "03-INFRA" / "agent-universal-layer"
    for folder in ("modules", "team", "trust"):  # what a real install has beside the engine
        shutil.copytree(REAL_UL / folder, engine / folder, dirs_exist_ok=True)
    problems = []
    for argv in OUTPUT_COMMANDS:
        for lang, foreign, label in (("en", ITALIAN_TELLS, "Italian"), ("it", ENGLISH_TELLS, "English")):
            _code, out, err = _call(argv, lang)
            mixed = sorted(_words(out + "\n" + err) & foreign)
            if mixed:
                lines = [ln.strip()[:110] for ln in (out + "\n" + err).splitlines() if _words(ln) & foreign]
                problems.append(f"{' '.join(argv)} ({lang}): {label} words {mixed} in {lines[:3]}")
    assert not problems, "\n".join(problems)


#: `--json` commands that reach the network, another process or the host, and say so in their own tests.
JSON_SKIPPED = frozenset({
    ("update",), ("init",), ("skill", "update"), ("mcp", "update"), ("skill", "bump"), ("mcp", "bump"),
    ("vault", "push"), ("vault", "publish"), ("vault", "groom"), ("local", "use"), ("local", "stop"),
    ("mcp", "check"), ("tool", "now"),
})


def _json_commands() -> list[list[str]]:
    """Every command that offers `--json`, with the arguments it cannot be run without."""
    found: list[list[str]] = []

    def walk(parser: argparse.ArgumentParser, path: tuple[str, ...]) -> None:
        subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]  # noqa: SLF001
        for action in subs:
            seen: set[int] = set()
            for name, child in action.choices.items():
                if id(child) not in seen:
                    seen.add(id(child))
                    walk(child, (*path, name))
        if subs or not path or path in JSON_SKIPPED:
            return
        if not any("--json" in a.option_strings for a in parser._actions):  # noqa: SLF001
            return
        argv = list(path)
        for a in parser._actions:  # noqa: SLF001
            if a.option_strings and a.required:
                argv += [a.option_strings[0], str(a.choices and next(iter(a.choices)) or "x")]
            elif not a.option_strings and a.nargs not in ("?", "*", argparse.REMAINDER) and a.dest != "help":
                argv.append(str(a.choices and next(iter(a.choices)) or "x"))
        found.append([*argv, "--json"])

    walk(build_parser(), ())
    return found


JSON_COMMANDS = _json_commands()


def test_every_json_command_prints_one_json_object_on_a_broken_manifest(sandbox, monkeypatch):
    """The contract of `--json`: stdout is one object, success or not, even when a manifest does not load."""
    assert len(JSON_COMMANDS) >= 15, "the walk found too few --json commands: the detection is broken"
    monkeypatch.setenv("KNOWLEDGE_VAULT_REMOTE", "local")
    (sandbox.mcp_dir / "manifest.yaml").write_text("servers: [unclosed\n", encoding="utf-8")
    (sandbox.skills_dir / "skills.manifest.yaml").write_text("", encoding="utf-8")
    failures = []
    for argv in JSON_COMMANDS:
        code, out, err = _call(argv, "en")
        try:
            payload = json.loads(out)
        except ValueError:
            failures.append(f"{' '.join(argv)}: exit {code}, stdout is not JSON: {out[:80]!r} stderr: {err[:120]!r}")
            continue
        if not isinstance(payload, dict):
            failures.append(f"{' '.join(argv)}: JSON but not an object")
        elif code != 0 and not (payload.get("error") or payload.get("ok") is False or payload.get("problems") or payload.get("healthy") is False):
            failures.append(f"{' '.join(argv)}: exit {code} with no error in the object")
    assert not failures, "\n".join(failures)
