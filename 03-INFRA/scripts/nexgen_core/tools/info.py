"""Visual system status banner and info screen for NeXgen Engine.

Styled according to the NeXgen Engine design system (Emerald #00E5B8 & Slate Dark),
providing an informative, human-readable terminal dashboard.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from nexgen_core import __version__
from nexgen_core.config import RUNTIMES
from nexgen_core.i18n import t
from nexgen_core.modules import modules_state
from nexgen_core.paths import (
    resolve_engine_root,
    resolve_home,
    resolve_state_dir,
    resolve_vault_data,
)


def _supports_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not hasattr(sys.stdout, "isatty") or not sys.stdout.isatty():
        return False
    return True


USE_COLOR = _supports_color()


def _c(code: str) -> str:
    return code if USE_COLOR else ""


C_RESET = _c("\033[0m")
C_BOLD = _c("\033[1m")
C_DIM = _c("\033[2m")
C_EMERALD = _c("\033[38;2;0;229;184m")     # #00E5B8
C_SLATE = _c("\033[38;2;130;138;148m")      # #828A94
C_DARK_SLATE = _c("\033[38;2;60;66;75m")   # #3C424B
C_WHITE = _c("\033[38;2;241;241;237m")     # #F1F1ED
C_GREEN = _c("\033[38;2;52;211;153m")      # #34D399
C_YELLOW = _c("\033[38;2;251;191;36m")     # #FBBF24

LOGO_LINES = [
    r"  \ \   \       / / ",
    r"   \ \   \     / /  ",
    r"    \ \   \   / /   ",
    r"     \ \   \ / /    ",
    r"      \ \   X /     ",
    r"      / /  / \ \    ",
    r"     / /  /   \ \   ",
    r"    / /  /     \ \  ",
]


def _last_sync_at(home: Path) -> str | None:
    """When the guard last completed a cycle, as ISO 8601, or null.

    The source is the `agent-guard-liveness` file the heartbeat already writes
    at the end of a cycle (`beat.LIVENESS_FILE_NAME`): its first line is a Unix
    timestamp, kept first so an older engine reading it still works. A cycle
    that completed with failed phases is still a completed cycle, and the doctor
    reports those phases separately. No file, or a first line that is not a
    number, answers null instead of a guessed time.
    """
    from nexgen_core.beat import LIVENESS_FILE_NAME

    try:
        first = (resolve_state_dir(home) / LIVENESS_FILE_NAME).read_text(encoding="utf-8").splitlines()[0]
        return datetime.fromtimestamp(float(first)).astimezone().isoformat()
    except (OSError, ValueError, IndexError, OverflowError):  # nexgen: allow reason="no record means null: info invents no timestamp"
        return None


def _detect_runtimes(home: Path) -> list[str]:
    runtimes = []
    if (home / ".claude").exists() or (home / ".claude.json").exists():
        runtimes.append("Claude Code")
    if (home / ".codex").exists() or shutil.which("codex"):
        runtimes.append("Codex")
    if shutil.which("opencode") or (home / ".config" / "opencode").exists():
        runtimes.append("OpenCode")
    if shutil.which("agy") or (home / ".gemini" / "antigravity-ide").exists():
        runtimes.append("Antigravity")
    from nexgen_core.runtimes import REGISTRY

    runtimes.extend(label for name, label in (("openclaw", "OpenClaw"), ("dsh", "DeepSeek Harness"))
                    if REGISTRY[name].is_installed(home))
    return runtimes or ["Standard CLI"]


def _secrets_status(vault: Path, home: Path) -> str:
    secrets_age = vault / "99-SECRETS" / "secrets.yaml.age"
    secrets_env = home / ".config" / "nexgen" / "secrets.env"
    secrets_key = home / ".config" / "nexgen" / "secrets" / "identity.agekey"

    secrets_status = "unconfigured"
    if secrets_age.is_file():
        if secrets_key.is_file() and secrets_env.is_file():
            secrets_status = "age multi-recipient (zero-passphrase, active)"
        elif secrets_key.is_file():
            secrets_status = "age (enrolled, needs materialize)"
        else:
            secrets_status = "age (encrypted, unenrolled host)"
    return secrets_status


def _doctor_summary(vault: Path, home: Path, engine_root: Path) -> str:
    doctor_status = "operational"
    try:
        from nexgen_core.doctor import Doctor
        report = Doctor(vault_data=vault, home=home, engine_root=engine_root).run_diagnostics()
        if report.is_healthy:
            doctor_status = f"{report.ok_count}/{len(report.outcomes)} checks pass (healthy)"
        else:
            doctor_status = f"{report.ok_count}/{len(report.outcomes)} pass ({len(report.broken)} broken)"
        if report.warnings:
            doctor_status += f", {len(report.warnings)} warnings"
    except Exception:  # noqa: BLE001 - info tolerates unreadable state
        doctor_status = "not evaluated"
    return doctor_status


def _count_notes(vault: Path) -> int:
    notes_count = 0
    if vault.is_dir():
        try:
            notes_count = len(list(vault.rglob("*.md")))
        except OSError:
            pass
    return notes_count


def _collect_extensions(home: Path, vault: Path, engine_root: Path) -> dict[str, Any]:
    try:
        from nexgen_core import extensions as ext

        return ext.collect(home=home, vault_data=vault, engine_root=engine_root)
    except Exception:  # noqa: BLE001 - info tolerates unreadable state
        return {"errors": [t("could not read the installed connectors and skills")]}


def get_engine_info(vault_data: Path | None = None) -> dict[str, Any]:
    """Gathers structured system and engine state."""
    home = resolve_home()
    vault = resolve_vault_data(home, vault_data)
    engine_root = resolve_engine_root(home)

    runtimes = _detect_runtimes(home)

    # Modules
    m_states = []
    try:
        m_states = modules_state(vault, engine_root)
    except Exception:  # noqa: BLE001 - info tolerates unreadable state
        pass

    secrets_status = _secrets_status(vault, home)
    doctor_status = _doctor_summary(vault, home, engine_root)
    notes_count = _count_notes(vault)
    extensions = _collect_extensions(home, vault, engine_root)

    return {
        "version": __version__,
        "os": f"{platform.system()} {platform.machine()}",
        "host": platform.node() or "localhost",
        "python": sys.version.split()[0],
        "vault_path": str(vault),
        "engine_root": str(engine_root),
        "runtimes": runtimes,
        "modules": [(m.module.id, m.state, m.note) for m in m_states],
        "secrets": secrets_status,
        "doctor": doctor_status,
        "notes_count": notes_count,
        "last_sync_at": _last_sync_at(home),
        "extensions": extensions,
    }


_PROVENANCE_LABEL = {
    "engine": lambda: t("core"),
    "yours": lambda: t("yours"),
    "third-party": lambda: t("third-party"),
}

_WHERE_LABEL = {
    "direct": lambda: t("direct"),
    "gateway": lambda: t("lazy"),
    "mixed": lambda: t("mixed"),
    "off": lambda: t("off"),
}


def _mix(counted: dict[str, int]) -> str:
    return " · ".join(f"{n} {_PROVENANCE_LABEL[k]()}" for k, n in counted.items() if n)


def _extension_lines(ext: dict[str, Any], show_all: bool) -> list[str]:
    """The connectors and skills sections: what is installed, whose it is, what is pinned, what moved upstream."""
    from nexgen_core import extensions, info_notes

    out: list[str] = []
    mcp, skills = ext.get("mcp", []), ext.get("skills", [])
    for error in ext.get("errors", []):
        out.append(f"  {C_YELLOW}! {error}{C_RESET}")

    out.append(f"  {C_EMERALD}{C_BOLD}{t('CONNECTORS (MCP)')}{C_RESET}  {C_SLATE}{len(mcp)} · {_mix(extensions.counts(mcp))}{C_RESET}")
    if mcp:
        width = max(len(r["name"]) for r in mcp)
        for r in mcp:
            where = _WHERE_LABEL[r["where"]]() if r["state"] != "trial" else t("trial")
            pin = r["pin"] or ("" if r["pin_state"] == "none" else "?")
            origin = _PROVENANCE_LABEL[r["provenance"]]()
            limited = f" ({', '.join(r['clis'])})" if r["clis"] and len(r["clis"]) < len(r["placement"]) else ""
            out.append(f"  {C_SLATE}•{C_RESET} {r['name'].ljust(width)}  {origin.ljust(11)} {where.ljust(8)} {C_DIM}{pin}{limited}{C_RESET}")
            notes = info_notes.mcp_notes(r)
            for note in notes:
                out.append(f"      {C_YELLOW}↳ {note}{C_RESET}")
    out.append("")

    out.append(f"  {C_EMERALD}{C_BOLD}{t('SKILLS')}{C_RESET}  {C_SLATE}{len(skills)} · {_mix(extensions.counts(skills))}{C_RESET}")
    shown = [r for r in skills if show_all or r["provenance"] == "third-party" or r["engine_copy"] is not None
             or not r["in_library"] or r["update"].get("state") == "stale"]
    if shown:
        width = max(len(r["name"]) for r in shown)
        for r in shown:
            out.append(f"  {C_SLATE}•{C_RESET} {r['name'].ljust(width)}  {_PROVENANCE_LABEL[r['provenance']]().ljust(11)} {C_DIM}{r['pin']}{C_RESET}")
            for note in info_notes.skill_notes(r):
                out.append(f"      {C_YELLOW}↳ {note}{C_RESET}")
    hidden = len(skills) - len(shown)
    if hidden > 0:
        out.append(f"  {C_DIM}{t('{count} more (yours, or core ones that follow the engine): nexgen info --all', count=hidden)}{C_RESET}")
    if ext.get("skills_outside_manifest"):
        out.append(f"  {C_DIM}{t('outside the manifest (kept, never deleted): {names}', names=', '.join(ext['skills_outside_manifest']))}{C_RESET}")
    out.append("")

    modules = ext.get("modules", [])
    if modules:
        out.append(f"  {C_EMERALD}{C_BOLD}{t('THIRD-PARTY INSIDE MODULES')}{C_RESET}  {C_SLATE}{len(modules)}{C_RESET}")
        width = max(len(r["name"]) for r in modules)
        for r in modules:
            out.append(f"  {C_SLATE}•{C_RESET} {r['name'].ljust(width)}  {C_DIM}{r['component']}  {r['pinned']}{C_RESET}")
            for note in info_notes.module_notes(r):
                out.append(f"      {C_YELLOW}↳ {note}{C_RESET}")
        out.append("")

    for text, kind in info_notes.update_footer(ext):
        colour = C_YELLOW if kind == info_notes.ALERT else C_DIM
        out.append(f"  {colour}{text}{C_RESET}")
    out.append("")
    return out


_CELL_LABELS = ("Behavior", "Configuration", "Memory", "Active", "Standby/Off", "State", "Secrets Store", "Health/Doctor")


def _cell(label: str) -> str:
    """A bullet and its translated label, padded so every value starts in one column whatever the language."""
    width = max(15, 1 + max(len(t(name)) + 1 for name in _CELL_LABELS))
    text = f"{t(label)}:"
    return f"{C_SLATE}• {text}{C_RESET}" + " " * (width - len(text))


def _banner(info: dict[str, Any]) -> list[str]:
    out = [""]

    header_right = [
        f"{C_BOLD}{C_WHITE}neXgen Engine{C_RESET}  {C_EMERALD}v{info['version']}{C_RESET}",
        f"{C_SLATE}{t('AI OPERATING LAYER')}{C_RESET}",
        "",
        f"{C_WHITE}{t('One Canonical Source. Any Agent. Always in Sync.')}{C_RESET}",
        f"{C_EMERALD}[{C_RESET} {C_BOLD}{t('BEHAVIOR')}{C_RESET} {C_EMERALD}]{C_RESET}  {C_EMERALD}[{C_RESET} {C_BOLD}{t('CONFIGURATION')}{C_RESET} {C_EMERALD}]{C_RESET}  {C_EMERALD}[{C_RESET} {C_BOLD}{t('MEMORY')}{C_RESET} {C_EMERALD}]{C_RESET}",
        "",
        f"{C_SLATE}{t('Host:')}{C_RESET} {info['host']} ({info['os']}) · Python {info['python']}",
        f"{C_SLATE}Vault:{C_RESET} {info['vault_path']} ({t('{count} notes', count=info['notes_count'])})",
    ]

    for i in range(max(len(LOGO_LINES), len(header_right))):
        logo_part = LOGO_LINES[i] if i < len(LOGO_LINES) else " " * 24
        info_part = header_right[i] if i < len(header_right) else ""
        out.append(f"  {C_EMERALD}{logo_part:<24}{C_RESET}   {info_part}")

    out.append("")
    out.append(f"  {C_DARK_SLATE}{'─' * 74}{C_RESET}")
    out.append("")
    return out


def _planes(info: dict[str, Any]) -> list[str]:
    out = []
    # Section 1: The Three Planes
    out.append(f"  {C_EMERALD}{C_BOLD}{t('PLANES & RUNTIMES')}{C_RESET}")
    runtimes_str = ", ".join(info["runtimes"])
    configured = t("4 Target Runtimes ({runtimes})", runtimes=f"{C_WHITE}{runtimes_str}{C_RESET}")
    out.append(f"  {_cell('Behavior')}{t('AGENTS.md canonical bootstrap (universal rules)')}")
    out.append(f"  {_cell('Configuration')}{configured}")
    out.append(f"  {_cell('Memory')}{t('KnowledgeVault (CAS per-section lock, Git versioned)')}")
    out.append("")
    return out


def _modules_overview(info: dict[str, Any]) -> list[str]:
    out = []
    # Section 2: Modules Overview
    out.append(f"  {C_EMERALD}{C_BOLD}{t('MODULES (CATALOG & PER-MACHINE STATE)')}{C_RESET}")
    if info["modules"]:
        active = [f"{m[0]} ({m[1]})" for m in info["modules"] if m[1] != "absent"]
        absent = [m[0] for m in info["modules"] if m[1] == "absent"]

        active_str = f"{C_GREEN}{', '.join(active)}{C_RESET}" if active else f"{C_SLATE}{t('none')}{C_RESET}"
        absent_str = f"{C_SLATE}{', '.join(absent)}{C_RESET}" if absent else f"{C_SLATE}{t('none')}{C_RESET}"

        out.append(f"  {_cell('Active')}{active_str}")
        out.append(f"  {_cell('Standby/Off')}{absent_str}")
    else:
        empty = t("No modules declared yet (run 'nexgen modules list')")
        out.append(f"  {_cell('State')}{C_SLATE}{empty}{C_RESET}")
    out.append("")
    return out


def _security_and_footer(info: dict[str, Any]) -> list[str]:
    out = []
    # Section 3: Security & Health
    out.append(f"  {C_EMERALD}{C_BOLD}{t('SECURITY & DIAGNOSTICS')}{C_RESET}")
    out.append(f"  {_cell('Secrets Store')}{info['secrets']}")
    out.append(f"  {_cell('Health/Doctor')}{C_GREEN}● {info['doctor']}{C_RESET}")
    out.append("")
    out.append(f"  {C_DARK_SLATE}{'─' * 74}{C_RESET}")
    footer = t("Run 'nexgen doctor' for full diagnosis · 'nexgen modules list' for module matrix")
    out.append(f"  {C_DIM}{footer}{C_RESET}")
    out.append("")
    return out


def render_info(as_json: bool = False, vault_data: Path | None = None, show_all: bool = False) -> str:
    info = get_engine_info(vault_data)
    if as_json:
        return json.dumps(info, indent=2)

    out = _banner(info)
    out.extend(_planes(info))
    out.extend(_modules_overview(info))
    out.extend(_extension_lines(info.get("extensions", {}), show_all))
    out.extend(_security_and_footer(info))
    return "\n".join(out)


def _bootstrap_targets(home: Path) -> list[tuple[str, Path, str]]:
    from nexgen_core.guard_instructions import claude_pointer_path
    from nexgen_core.paths import dsh_agents_file

    return [
        # Claude's user-scope file, where the guard writes the pointer now; `~/CLAUDE.md` is
        # the old home file the guard removes, so reporting it showed "absent" for ever.
        ("claude", claude_pointer_path(home), "pointer"),
        ("codex", home / ".codex" / "AGENTS.md", "mirror"),
        ("antigravity", home / ".gemini" / "config" / "AGENTS.md", "mirror"),
        ("opencode", home / ".config" / "opencode" / "AGENTS.md", "scope"),
        # DSH loads this file as its user-global instructions, and the guard leaves a real
        # one alone (it may be the identity layer's), so it is a scope file, not a mirror.
        ("dsh", dsh_agents_file(home), "scope"),
    ]


def _instruction_state(path: Path, kind: str, vault_data: Path) -> str:
    """Says not just whether the file is there, but whether it still tells the truth.

    "Present" isn't enough: a real copy that has stopped matching the
    canonical file is exactly the case this inventory needs to catch.
    """
    import hashlib

    from nexgen_core.paths import canonical_instructions

    canon = canonical_instructions(vault_data)
    if not path.exists() and not path.is_symlink():
        return "absent"
    if path.is_symlink():
        try:
            target = path.resolve()
        except OSError as exc:
            return f"unreadable ({exc})"
        if not target.exists():
            return f"broken link -> {target}"
        if kind == "scope":
            canon_file = canon.is_file()
            same = canon_file and target == canon.resolve()
            return f"link -> {target}" + ("" if same else " (not the canonical bootstrap)")
        return f"link -> {target}"
    try:
        body = path.read_bytes()
    except OSError as exc:
        return f"unreadable ({exc})"
    if kind == "scope":
        # V2 loads this file's content as instructions. A real file here is
        # the private identity layer's derivative until proven otherwise:
        # census, not diagnosis -- the doctor owns the verdict.
        if str(canon) in body.decode("utf-8", "replace"):
            return "real file referencing the canonical bootstrap"
        return "real file (verify it references the canonical bootstrap)"
    if kind == "pointer":
        return "pointer" if str(canon) in body.decode("utf-8", "replace") else "diverged: does not name the canonical file"
    if not canon.is_file():
        return "real copy (canonical file doesn't exist, can't compare)"
    same = hashlib.sha256(body).hexdigest() == hashlib.sha256(canon.read_bytes()).hexdigest()
    return "copy aligned" if same else "diverged: real copy differs from the canonical file"


def _native_memory_report(home: Path) -> list[tuple[str, str]]:
    """The memories each runtime keeps on its own, alongside the Vault.

    This isn't a diagnosis: it's a census, because onboarding needs to be
    able to tell the user what already exists before proposing to adopt or
    reset it.
    """
    out: list[tuple[str, str]] = []

    claude_memory = home / ".claude" / "memory"
    if claude_memory.is_dir():
        facts = sum(1 for _ in claude_memory.rglob("*.md"))
        out.append(("claude", t("{count} durable facts in {path}", count=facts, path=claude_memory)))
    else:
        out.append(("claude", t("no native memory")))

    for label, path in (
        ("codex", home / ".codex" / "sessions"),
        ("antigravity", home / ".gemini" / "tmp"),
    ):
        if path.is_dir():
            count = sum(len(files) for _, _, files in os.walk(path))
            out.append((label, t(
                "{count} transcript files in {path} (to be distilled, not structured memory)",
                count=count, path=path,
            )))
        else:
            out.append((label, t("no transcripts")))

    # OpenCode V2 keeps sessions under the XDG data dir (sqlite + sidecars);
    # the pre-V2 `~/.opencode/storage` is only a fallback for machines that
    # never migrated. Reporting the wrong root would census an empty room.
    for candidate in (
        home / ".local" / "share" / "opencode",
        home / ".opencode" / "storage",
    ):
        if candidate.is_dir():
            count = sum(len(files) for _, _, files in os.walk(candidate))
            out.append(("opencode", t(
                "{count} transcript files in {path} (to be distilled, not structured memory)",
                count=count, path=candidate,
            )))
            break
    else:
        out.append(("opencode", t("no transcripts")))

    return out


def inventory_lines(
    home: Path | None = None,
    vault_data: Path | None = None,
    engine_root: Path | None = None,
) -> tuple[list[str], int]:
    """The inventory rows: what is on this machine, against what should be there.

    Single owner of every inventory line: `cli/engine.py` only prints what
    this returns, without duplicating texts or formats.
    """
    from nexgen_core.renderer import McpRenderer
    from nexgen_core.skills import SkillMaterializer

    effective_home = resolve_home(home)
    effective_vault = resolve_vault_data(effective_home, vault_data)
    effective_engine = resolve_engine_root(effective_home, engine_root)
    problems = 0
    lines: list[str] = []

    lines.append(t(">>> MCP connectors per runtime"))
    renderer = McpRenderer(vault_data=effective_vault, engine_root=effective_engine, home=effective_home)
    for cli_name in RUNTIMES:
        servers = renderer.load_resolved_servers(cli_name)
        names = ", ".join(sorted(servers)) if servers else t("none")
        lazy = renderer.list_lazy_servers(cli_name)
        lazy_part = t(" — optional, not mounted: {names}", names=", ".join(lazy)) if lazy else ""
        lines.append(f"  {cli_name}: {len(servers)} — {names}{lazy_part}")

    lines.append("\n" + t(">>> Skills: manifest compared against the materialized library"))
    mat = SkillMaterializer(vault_data=effective_vault, engine_root=effective_engine, home=effective_home)
    declared = mat.load_manifest()
    materialized = [p.name for p in mat.library_dir.iterdir() if p.is_dir()] if mat.library_dir.is_dir() else []
    extras = sorted(m for m in materialized if m not in declared)
    missing = sorted(s for s in declared if s not in materialized)
    lines.append(t("  {materialized} materialized, {declared} declared", materialized=len(materialized), declared=len(declared)))
    if extras:
        lines.append(t("  outside the manifest (kept, never deleted): {names}", names=", ".join(extras)))
    if missing:
        lines.append(t("  declared but not materialized yet: {names}", names=", ".join(missing)))
        problems += 1

    lines.append("\n" + t(">>> Instructions per runtime"))
    for label, path, kind in _bootstrap_targets(effective_home):
        state = _instruction_state(path, kind, effective_vault)
        lines.append(f"  {label}: {state}")
        if state.startswith("diverged"):
            problems += 1

    lines.append("\n" + t(">>> Runtimes' native memories"))
    for label, note in _native_memory_report(effective_home):
        lines.append(f"  {label}: {note}")

    lines.append("\n" + t("Read-only: nothing was modified."))
    return lines, (2 if problems else 0)
