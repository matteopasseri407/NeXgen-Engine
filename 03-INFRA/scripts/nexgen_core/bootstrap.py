#!/usr/bin/env python3
# nexgen: one-job reason="preflight prerequisites and interactive configuration"
"""First run: what's missing, what's there, and what's the next step.

This logic used to exist twice, in `install.sh` and `install.ps1`, kept in
step by hand. They had already drifted: one of them warned that jq is also
needed by the health scripts, the other didn't. Now it exists exactly once,
and the two installers are shells that find Python and hand off here.

It goes all the way: prerequisites, vault structure, the questions about the
memory, the profile written from the answers, the authoritative remote named, and the
first alignment run — ending on one outcome, ready or what is missing and
how to fix it. `INIT.md` stays as the richer guided path for whoever wants
it, and as the only step that genuinely needs a conversation: offering to
ingest the user's own documents.

`--check` remains exactly what it says: it writes nothing at all.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import bootstrap_runtime, keyboard  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.bootstrap_desktop import (  # noqa: E402,F401 - moved out; re-exported for callers
    _EXACT_REF_RE,
    _adopted_entries,
    _display_name,
    _masked_servers,
    _read_desktop_servers,
    _referenced_secret_names,
    desktop_app_orphans,
    print_desktop_stubs,
)
from nexgen_core.bootstrap_secrets import _ask, wire_absorbed_secrets  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core import browser_mode  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.first_run import (  # noqa: E402 - sys.path shim for cloned checkout
    FAILED,
    NO_IDENTITY,
    align_now,
    commit_setup,
    left_out,
    remaining_problems,
    seed_skill_manifest,
    write_remotes,
    write_user_profile,
)
from nexgen_core.install_path import path_setup_note  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.first_run_report import Report, next_steps  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.marks import safe_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.memory import apply as memory_apply  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.memory import choice as memory_choice  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.memory import flow as memory_flow  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.memory import questions as memory_questions  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.paths import installed_as_package, resolve_home  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.platforms import installed_desktop_apps  # noqa: E402 - sys.path shim for cloned checkout

#: The Python version below which the engine won't start.
MINIMUM_PYTHON = (3, 11)

#: The folders a vault must have. If missing, they get created.
SCAFFOLD_DIRS = ("01-NOTES", "02-PROJECTS", "04-NOW", "99-INDEX", "99-SECRETS")

#: The files without which the clone isn't complete. If missing, we just say so.
SCAFFOLD_FILES = (
    "INIT.md",
    "00-START-HERE.md",
    "99-INDEX/USER-PROFILE.md",
    "03-INFRA/agent-universal-layer/instructions/AGENTS.md",
)


@dataclass(frozen=True)
class Finding:
    """A preflight outcome: what was checked, how it went, and the remedy."""

    label: str
    ok: bool
    required: bool = True
    remedy: str = ""


def _colour(stream) -> dict[str, str]:
    """Colors only if someone can actually see them."""
    if not stream.isatty() or os.environ.get("NO_COLOR"):
        return dict.fromkeys(("bold", "dim", "reset", "green", "red", "yellow", "cyan"), "")
    return {
        "bold": "\033[1m", "dim": "\033[2m", "reset": "\033[0m",
        "green": "\033[32m", "red": "\033[31m", "yellow": "\033[33m", "cyan": "\033[36m",
    }


def package_hint() -> str:
    """How to install a package on this system."""
    system = platform.system()
    if system == "Darwin":
        if shutil.which("brew"):
            return "brew install"
        return t("install Homebrew (https://brew.sh), then: brew install")
    if system == "Windows":
        return "winget install"
    for manager, command in (("apt", "sudo apt install"), ("dnf", "sudo dnf install"),
                             ("pacman", "sudo pacman -S"), ("zypper", "sudo zypper install")):
        if shutil.which(manager):
            return command
    return t("your system's package manager")


def preflight(check: bool = False) -> list[Finding]:
    """What's needed, and what's actually there.

    `check` decides the severity of the one requirement the installer answers for
    itself: with `--check` nothing is created, so a missing PyYAML says what the
    real run does and never blocks a read-only pass.
    """
    hint = package_hint()
    found: list[Finding] = []

    found.append(Finding("git", shutil.which("git") is not None, True, f"{hint} git"))

    version_ok = sys.version_info >= MINIMUM_PYTHON
    wanted = ".".join(str(n) for n in MINIMUM_PYTHON)
    found.append(Finding(
        f"Python {platform.python_version()}", version_ok, True,
        t("needs Python {wanted} or later → {hint} python3", wanted=wanted, hint=hint),
    ))

    # Not `pip install pyyaml`: on Ubuntu 24.04 that is refused (PEP 668) and
    # never worked. The engine builds its own environment instead.
    found.append(Finding(
        "PyYAML", bootstrap_runtime.yaml_available(), required=not check,
        remedy=t("the installer creates it in the engine's own Python environment "
                 "(on Ubuntu this needs 'sudo apt install python3-venv')"),
    ))

    if blocker := bootstrap_runtime.environment_blocker():
        found.append(Finding("venv", False, True, blocker))

    # The rest is useful but not blocking: reporting it as blocking would
    # make people reinstall things they don't need.
    found.append(Finding(
        "node/npx", shutil.which("npx") is not None, False,
        t("needed for the save reminders, and for MCP connectors or skills installed via npx"),
    ))
    found.append(Finding(
        "gpg", shutil.which("gpg") is not None, False,
        t("only needed if you keep encrypted secrets in 99-SECRETS/"),
    ))
    found.append(Finding(
        "docker", shutil.which("docker") is not None, False,
        t("only needed for the full install on this machine (nexgen stack up)"),
    ))
    return found


TEMPLATE_URL = "https://github.com/matteopasseri407/NeXgen-Engine.git"


def scaffold(root: Path, write: bool) -> list[Finding]:
    """The folders and files a vault must have.

    A folder that lacks the template files is not a vault yet, and nothing is created in it: the folders would only
    make it non-empty and block the `git clone` of the template that it needs next.
    """
    found: list[Finding] = []
    template_missing = [name for name in SCAFFOLD_FILES if not (root / name).is_file()]
    write = write and not template_missing
    for name in SCAFFOLD_DIRS:
        target = root / name
        if target.is_dir():
            found.append(Finding(f"{name}/", True))
            continue
        if write:
            target.mkdir(parents=True, exist_ok=True)
            (target / ".gitkeep").touch()
            found.append(Finding(t("{name}/ (created)", name=name), True))
        else:
            found.append(Finding(f"{name}/", False, True, t("rerun without --check to create it")))

    nothing_there = len(template_missing) == len(SCAFFOLD_FILES)
    for name in SCAFFOLD_FILES:
        found.append(Finding(
            name, (root / name).is_file(), True,
            t("this folder is not a vault yet: clone the template into it first: git clone {url} {root}", url=TEMPLATE_URL, root=root)
            if nothing_there
            else t("the clone looks incomplete: double-check you cloned the whole repository"),
        ))
    return found


def detect_clis(home: Path | None = None) -> list[str]:
    """Which command-line assistants are on this machine.

    We check for the binary, not a folder: inferring "installed" from a
    folder the layer itself creates is a defect that's already bitten us
    twice.
    """
    home_dir = resolve_home(home)
    found = [name for name in ("claude", "codex", "opencode") if shutil.which(name)]
    if shutil.which("agy") or (home_dir / ".gemini" / "settings.json").is_file():
        found.append("antigravity")
    # OpenClaw and the harness the Windows installer leaves off the PATH: each adapter says whether it is here.
    from nexgen_core.runtimes import REGISTRY

    found.extend(name for name in ("openclaw", "dsh") if REGISTRY[name].is_installed(home_dir))
    # A desktop app shares its config with a CLI target: ChatGPT with Codex
    # (~/.codex), Antigravity IDE with Antigravity (~/.gemini). Its presence
    # alone is enough to configure that target, so an app-only machine is not
    # skipped. The target is listed once, however many of its surfaces exist.
    for app in installed_desktop_apps():
        for target in app.targets:
            if target not in found:
                found.append(target)
    return found


def install_launchers(root: Path, home: Path | None = None) -> str:
    """Generates the commands, if the engine lives in this clone.

    The home is asked for, never assumed. Without this the installer wrote
    into the real `~/.local/bin` even under a sandbox home — which is how a
    throwaway test left this machine's commands pointing at a directory in
    /tmp that was then deleted. Three separate incidents, one cause.
    """
    scripts_dir = root / "03-INFRA" / "scripts"
    if not (scripts_dir / "nexgen_core").is_dir():
        return ""
    sys.path.insert(0, str(scripts_dir))
    try:
        from nexgen_core.shims import install_shims

        installed = install_shims(scripts_dir=scripts_dir, home=resolve_home(home))
        return t("{count} commands installed in ~/.local/bin", count=len(installed))
    except Exception as exc:  # noqa: BLE001 - bootstrap reports, never raises
        return t("commands not installed ({error})", error=exc)


def guided_profile() -> tuple[str, str]:
    """Two questions, and the resulting profile. Writes nothing."""
    clis = _ask(t("How many CLIs will you use?"), "1 / 2+")
    machines = _ask(t("How many machines do you want kept in sync?"), "1 / 2+")
    arch = _ask(t("Where do the services live?"), t("N=none / H=here / S=on a server"))

    profile = "MULTI" if ("2" in clis or "2" in machines) else "MINIMAL"
    mode = {"h": "LOCAL-FULL", "s": "CLOUD-SERVER"}.get(arch[:1], "LOCAL-ONLY")
    return profile, mode


def profile_for(plan: memory_flow.Plan) -> tuple[str, str]:
    """The installation profile a form of memory stands for. Everything else has a default."""
    if plan.form in ("server", "company") or (plan.choice and plan.choice.where != memory_choice.HERE):
        return "MULTI", "CLOUD-SERVER"
    return "MINIMAL", "LOCAL-ONLY"


def _sym(char: str, fallback: str, stream: object) -> str:
    try:
        char.encode(getattr(stream, "encoding", None) or "utf-8")
        return char
    except (UnicodeEncodeError, TypeError):
        return fallback


def render(findings: list[Finding], title: str, stream=None) -> int:
    """Prints a block of outcomes and returns how many requirements are missing.

    The default stream is looked up when called: bound at import it kept pointing at whatever
    `sys.stdout` was then, and failed with "I/O operation on closed file" once that was replaced.
    """
    stream = stream if stream is not None else sys.stdout
    c = _colour(stream)
    ok_sym = _sym("✓", "[OK]", stream)
    err_sym = _sym("✗", "[X]", stream)
    warn_sym = _sym("○", "[o]", stream)
    print(safe_text(f"\n{c['bold']}{c['cyan']}{title}{c['reset']}", stream), file=stream)
    missing = 0
    for f in findings:
        if f.ok:
            print(safe_text(f"  {c['green']}{ok_sym}{c['reset']} {f.label}", stream), file=stream)
        elif f.required:
            print(safe_text(f"  {c['red']}{err_sym}{c['reset']} {f.label} — {f.remedy}", stream), file=stream)
            missing += 1
        else:
            print(safe_text(f"  {c['yellow']}{warn_sym}{c['reset']} {f.label} — {f.remedy}", stream), file=stream)
    return missing


def _parse_bootstrap_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="nexgen-bootstrap",
        description=t("Checks prerequisites, prepares the vault, and says what the next step is."),
    )
    parser.add_argument("--check", "--dry-run", dest="check", action="store_true",
                        help=t("Checks only: no questions and no writes"))
    parser.add_argument("--yes", action="store_true",
                        help=t("Ask nothing: use the default answer to every question"))
    parser.add_argument("--json", action="store_true",
                        help=t("Print what was done and what is left as one JSON object (asks nothing)"))
    parser.add_argument("--advanced", action="store_true",
                        help=t("Ask the detailed questions: how many assistants, machines, where the services live"))
    parser.add_argument("--local", action="store_true",
                        help=t("Same as --yes: single machine, no questions, no secrets, no remote required"))
    parser.add_argument("--root", default=None, help=t("Vault root (default: the repository folder)"))
    memory_choice.add_options(parser)
    return parser.parse_args(argv)


def _resolve_bootstrap_root(args: argparse.Namespace) -> Path | None:
    """The vault to prepare, or None after saying why there is none."""
    if args.root:
        return Path(args.root)
    if installed_as_package():
        # The default root is the repository folder. An installed package has none: the
        # path computed from this file points inside the tool's virtual environment, and
        # the scaffold used to be written there (even with --check, which did not exist).
        print(t(
            "This engine is installed as a package, so there is no repository folder to use as the vault. "
            "Pass --root PATH (for example ~/KnowledgeVault)."
        ), file=sys.stderr)
        return None
    return Path(__file__).resolve().parents[3]


def _run_preflight_checks(root: Path, *, check: bool) -> tuple[int, list[str], list[str]]:
    missing = render(preflight(check=check), "1 · " + t("Prerequisites"))
    missing += render(scaffold(root, write=not check), "2 · " + t("Vault structure"))

    clis = detect_clis()
    # Not a missing requirement any more. The engine's job is to configure
    # assistants; installing it before any of them exist is a legitimate
    # order, and the next alignment picks up whatever appears later.
    found = [Finding(name, True) for name in clis] or [Finding(
        t("no assistant found yet"), False, required=False,
        remedy=t(
            "install Claude Code, Codex, OpenCode or Antigravity when you want one: "
            "the engine will configure it on its own from then on"
        ),
    )]
    desktop_new = desktop_app_orphans(root)
    if desktop_new:
        found.append(Finding(
            t("Claude Desktop app holds {count} MCP server(s) outside the manifest: {names}",
              count=len(desktop_new), names=", ".join(_display_name(n) for n in desktop_new)),
            False, required=False,
            remedy=t("absorb them with 'nexgen import --from claude-desktop'"),
        ))
    missing += render(found, "3 · " + t("Assistants found on this machine"))
    return missing, clis, desktop_new


def _absorb_desktop_servers(root: Path, desktop_new: list[str]) -> None:
    """Advanced path only: offers the Claude Desktop servers that sit outside the manifest, read-only."""
    answer = _ask(
        t("Absorb the {count} Claude Desktop MCP server(s) into the manifest now (review stub, nothing applied)?",
          count=len(desktop_new)),
        "y / N",
    )
    if answer.startswith("y"):
        adopted = print_desktop_stubs(desktop_new)
        refs = _referenced_secret_names(adopted)
        masked = _masked_servers(adopted)
        if refs or masked:
            wire_absorbed_secrets(root, refs, masked)


def _asks_nothing(args: argparse.Namespace) -> bool:
    """Whether this run takes the defaults and the options as they are."""
    return bool(args.check or args.local or args.yes or args.json
                or (memory_choice.given(args) and not keyboard.present()))


def _show_memory(plan: memory_flow.Plan, c: dict[str, str], report: Report) -> None:
    print(f"\n{c['bold']}{c['cyan']}" + t("Memory: here is what I will do") + c['reset'])
    for line in plan.lines:
        print(safe_text("  " + line))
    report.memory = plan.as_dict()


def _skip_questions(root: Path, c: dict[str, str], report: Report) -> None:
    """Nobody to answer. Do the part that needs no answers and say plainly
    what was skipped, and which command answers every question by default."""
    note = install_launchers(root)
    if note:
        print(f"\n{c['green']}{_sym('✓', '[OK]', sys.stdout)}{c['reset']} {note}")
    print("\n" + t("No keyboard and no --yes: the questions were skipped and nothing was set up (memory, profile and first alignment are missing). "
                   "Run 'sh install.sh --yes' or 'nexgen init --yes' to use the default answers."))
    report.todo = [{"id": "init", "who": "bot", "command": "nexgen init --yes",
                    "note": t("Uses the default answer to every question.")}]


def _advanced_questions(
    root: Path, args: argparse.Namespace, *, desktop_new: list[str], c: dict[str, str]
) -> tuple[str, str, memory_flow.Plan | None]:
    """The three fine questions. A memory already set up changes only if its options were passed."""
    print(f"\n{c['bold']}{c['cyan']}4 · " + t("Three questions") + c['reset'])
    profile, mode = guided_profile()
    if desktop_new:
        _absorb_desktop_servers(root, desktop_new)
    # No fourth question: a computer with no memory gets the default, shown before anything is written.
    wanted = memory_choice.given(args) or memory_flow.unset()
    plan = memory_flow.decide(args, root, interactive=False) if wanted else None
    return profile, mode, plan


def _choose_profile(
    root: Path, args: argparse.Namespace, *, desktop_new: list[str], c: dict[str, str], report: Report
) -> tuple[str, str, memory_flow.Plan | None] | None:
    asks_nothing = _asks_nothing(args)
    if not asks_nothing and not keyboard.present():
        _skip_questions(root, c, report)
        return None
    if args.advanced and not asks_nothing:
        profile, mode, plan = _advanced_questions(root, args, desktop_new=desktop_new, c=c)
    else:
        # With nothing to ask, the default answer to every question is what the
        # guided path gives to someone who has nothing to add. Everything
        # downstream is the same code, so alignment and verdict are identical.
        print(f"\n{c['bold']}{c['cyan']}4 · " + t("The memory") + c['reset'])
        plan = memory_flow.decide(args, root, interactive=not asks_nothing)
        profile, mode = profile_for(plan)
        if args.local and plan.choice is None:  # `--local` always meant one machine, whatever this one holds
            profile, mode = "MINIMAL", "LOCAL-ONLY"
    if plan is not None:
        _show_memory(plan, c, report)
        risky = plan.choice is not None and plan.choice.where != memory_choice.HERE
        if risky and not asks_nothing and not memory_questions.confirm(t("Go ahead?"), default=True):
            print("  " + t("Nothing was written."))
            return None
    print("\n  " + t("Profile:") + f" {c['bold']}{profile}{c['reset']} · "
          + t("Services:") + f" {c['bold']}{mode}{c['reset']}")
    return profile, mode, plan


def _show_steps(
    steps: list[tuple[str, bool, str]], *, c: dict[str, str], report: Report, warnings: set[str],
) -> None:
    """Prints what each step did, and keeps the warnings out of the problems.

    A warning is still shown in yellow with the command that fixes it; it just
    does not make the install look broken.
    """
    ok_sym = _sym("✓", "[OK]", sys.stdout)
    for step_id, ok, label in steps:
        if step_id in warnings:
            report.warnings.append(label)
            print(safe_text(f"  {c['yellow']}!{c['reset']} {label}"))
            continue
        report.did(step_id, ok, label)
        color, symbol = (c["green"], ok_sym) if ok else (c["yellow"], "!")
        print(safe_text(f"  {color}{symbol}{c['reset']} {label}"))


def _apply_setup(
    root: Path, *, profile: str, clis: list[str], c: dict[str, str], report: Report,
    plan: memory_flow.Plan | None = None,
) -> tuple[bool, str]:
    print(f"\n{c['bold']}{c['cyan']}5 · " + t("Setting it up") + c['reset'])
    steps: list[tuple[str, bool, str]] = []

    _written, message = write_user_profile(
        root, profile=profile, clis=clis,
        machines="primary (this one)" if profile == "MINIMAL" else "primary (this one), secondary",
    )
    steps.append(("profile", True, message))
    steps.append(("remotes", True, write_remotes(root, profile=profile)[1]))
    steps.append(("skills", True, seed_skill_manifest(root)[1]))
    if plan is not None and plan.choice is not None:
        steps.extend(("memory", ok, line) for ok, line in memory_apply.apply(plan.choice))
        if plan.choice.company:
            steps.append(("memory", True, memory_apply.company_registry(root, plan.choice)))
    browser = browser_mode.choose_headless(root)
    if browser:
        steps.append(("browser", True, browser))

    note = install_launchers(root)
    if note:
        steps.append(("commands", True, note))

    # The alignment refuses to work on a vault with uncommitted changes, and
    # it is right to. These files are the vault's content, so they belong in
    # its history before the alignment looks at it.
    spaces = [root / "03-INFRA" / "agent-universal-layer" / "mcp" / "spaces.yaml"] if plan and plan.choice and plan.choice.company else []
    history, history_message = commit_setup(root, [
        *spaces,
        root / "99-INDEX" / "USER-PROFILE.md",
        root / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml",
        root / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml",
    ])
    steps.append(("history", history != FAILED, history_message))
    path_note = path_setup_note()
    if path_note:
        steps.append(("path", True, path_note))

    # A machine that has never told git who it is still installs. The line
    # says what to run and is not counted among the problems; a commit that
    # failed for another reason (history == FAILED) still is.
    warnings = {"history"} if history == NO_IDENTITY else set()
    _show_steps(steps, c=c, report=report, warnings=warnings)

    aligned, message = align_now()
    report.did("align", aligned, message)
    mark = _sym("✓", "[OK]", sys.stdout) if aligned else _sym("✗", "[X]", sys.stdout)
    print(safe_text(f"  {c['green'] if aligned else c['red']}{mark}{c['reset']} {message}"))
    return aligned, message


def _print_memory_steps(plan: memory_flow.Plan | None, c: dict[str, str]) -> None:
    for step in plan.steps if plan else []:
        print(safe_text(f"  {c['yellow']}→{c['reset']} {step['note']}"))
        print(safe_text(f"      {step['command']}"))


def _report_outcome(
    *, root: Path, aligned: bool, message: str, mode: str, c: dict[str, str], report: Report, desktop_new: list[str],
    plan: memory_flow.Plan | None = None,
) -> int:
    print(safe_text(f"\n{c['bold']}{c['cyan']}6 · " + t("Where you are") + c['reset']))

    # Not "did the command return zero", but "is this machine actually set
    # up". They came apart during development, and the install said Ready
    # over an alignment that had produced nothing at all.
    count, problems = remaining_problems()
    for step in report.done:
        if not step["ok"] and step["label"] not in problems:
            problems.append(step["label"])
    count = max(count, len(problems))
    report.problems = problems
    report.ok = aligned and count == 0
    memory_steps = plan.steps if plan else []
    chosen = plan.choice if plan else None
    report.todo = memory_steps + next_steps(
        profile=report.profile, assistants=report.assistants, desktop_new=desktop_new, aligned=aligned,
        problems=max(count, 0), server_url=chosen.url if chosen else "")
    _print_memory_steps(plan, c)
    missing = left_out(resolve_home(), root, report.assistants)
    report.warnings.extend(missing)

    if report.ok:
        if report.warnings:
            # The installation finished; something is left, and it is not a
            # failure. Saying "Ready. Nothing else is required." here would be
            # the one lie an installer must never tell.
            print(safe_text(f"  {c['yellow']}"
                            + t("Installed. {count} thing(s) are left for you:",
                                count=len(report.warnings))
                            + f"{c['reset']}"))
            for line in report.warnings:
                print(safe_text(f"    - {line}"))
            print(safe_text(f"  {c['dim']}" + t("Everything else is in place.") + c['reset']))
        else:
            print(safe_text(f"  {c['green']}" + t("Ready.") + f"{c['reset']} " + t("Nothing else is required.")))
            if mode == "LOCAL-FULL":
                print(safe_text(f"  {c['dim']}→ " + t("the local services run here: 'nexgen stack up' starts them.") + c['reset']))
            elif mode == "CLOUD-SERVER":
                print(safe_text(f"  {c['dim']}→ " + t("the services live on a server: see 03-INFRA/deploy/.") + c['reset']))
        print(safe_text("\n  " + t("Next: 'nexgen orca plan' lists what sets Orca up here. Then write to your bot.")))
        print(safe_text("  " + t("From now on: 'nexgen doctor' tells you if anything is wrong, "
                                "and 'nexgen update' brings in a new version.")))
        return 0

    print(safe_text(f"  {c['yellow']}" + t("Installed. {count} thing(s) still need attention:", count=max(count, 0))
          + f"{c['reset']}"))
    for line in problems[:5]:
        print(safe_text(f"    - {line}"))
    if count > 5:
        print(safe_text(f"    {c['dim']}" + t("...and {more} more: run 'nexgen doctor'.", more=count - 5) + c['reset']))
    for line in missing:
        print(safe_text(f"    - {line}"))
    if not aligned:
        print(safe_text("\n  " + t("The alignment stopped first: {reason}", reason=message)))
    print(safe_text("  " + t("Run 'nexgen doctor' for the whole list; most of it clears "
                   "with 'nexgen sync'.")))
    return 1


def _main_impl(argv: list[str] | None, report: Report) -> int:
    args = _parse_bootstrap_args(argv)
    root = _resolve_bootstrap_root(args)
    if root is None:
        return 2
    c = _colour(sys.stdout)

    print(f"{c['bold']}{c['cyan']}" + t("NeXgen Engine · first run") + c['reset'])
    print(f"{c['dim']}" + t("A Git vault for your assistants' configuration and memory.") + c['reset'])

    # A clean Ubuntu has python3 without PyYAML, and its pip refuses to install
    # one: build the engine's own environment first, then run this same bootstrap
    # inside it. A --check pass writes nothing, so there it only reports.
    stopped = bootstrap_runtime.provision_before_prerequisites(
        list(sys.argv[1:] if argv is None else argv), check=args.check,
    )
    if stopped is not None:
        report.delegated = True
        return stopped

    # Options that cannot be applied are said before anything is written.
    preview = memory_flow.decide(args, root, interactive=False) if _asks_nothing(args) else None

    missing, clis, desktop_new = _run_preflight_checks(root, check=args.check)
    report.assistants = clis
    if missing:
        print(f"\n{c['red']}" + t("Something required is missing.") + f"{c['reset']} " + t("Fix it and rerun."))
        return 1

    if args.check:
        _show_memory(preview, c, report)
        print(f"\n{c['bold']}{c['cyan']}4 · " + t("Next step") + c['reset'])
        print("  " + t("Everything required is in place. Run the installer without --check."))
        report.ok = True
        report.todo = [{"id": "init", "who": "bot", "command": "nexgen init --yes",
                        "note": t("Everything required is in place. Run the installer without --check.")}]
        return 0

    chosen = _choose_profile(root, args, desktop_new=desktop_new, c=c, report=report)
    if chosen is None:
        return 0 if keyboard.present() else 2
    profile, mode, plan = chosen
    report.profile, report.services = profile, mode
    aligned, message = _apply_setup(root, profile=profile, clis=clis, c=c, report=report, plan=plan)
    return _report_outcome(root=root, aligned=aligned, message=message, mode=mode, c=c, report=report,
                           desktop_new=desktop_new, plan=plan)


def _run(argv: list[str] | None, report: Report) -> int:
    """The run, with memory options that cannot be applied answered as an error and its remedy."""
    try:
        return _main_impl(argv, report)
    except memory_choice.ChoiceError as exc:
        print(safe_text(f"{exc}\n{exc.remedy}"), file=sys.stderr)
        report.error, report.remedy = str(exc), exc.remedy
        return 2


def main(argv: list[str] | None = None) -> int:
    """Checks prerequisites, prepares the vault, and says what the next step is.

    With `--json` nothing is printed for a person: stdout carries exactly one
    object, what was done and what is left, in order, with each step's command,
    and the text a person would have read is in it as `text`.
    """
    report = Report()
    if "--json" not in (sys.argv if argv is None else argv):
        return _run(argv, report)
    spoken = io.StringIO()
    with contextlib.redirect_stdout(spoken):
        code = _run(argv, report)
    if not report.delegated:  # a re-executed run prints its own object
        print(json.dumps({**report.as_dict(), "text": spoken.getvalue().splitlines()}, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
