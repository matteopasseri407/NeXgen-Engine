"""What `import` found in one CLI's live config: the servers outside the manifest and their stubs.

Read-only, and shared by the human `--adopt` view and the JSON one. The functions are reached through the
renderer CLI module (`u`) so a test that replaces them there still counts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.i18n import t


@dataclass
class AdoptPlan:
    code: int = 0
    note: str = ""
    error: str = ""
    names: list[str] = field(default_factory=list)
    stubs: list[str] = field(default_factory=list)
    manifest_path: Path | None = None


def _stub(u, cli: str, name: str, spec: dict) -> tuple[str, str]:
    """One manifest stub, or the reason this live entry is refused."""
    transport = spec.get("transport")
    if "url" in spec and transport not in (None, "http", "streamable-http"):
        return "", t("the live config uses an HTTP transport the shared manifest cannot represent.")
    headers = spec.get("headers")
    unsupported_headers = sorted(
        str(key) for key in headers
        if not isinstance(key, str) or key.lower() != "authorization"
    ) if isinstance(headers, dict) else []
    if unsupported_headers:
        return "", t(
            "the live config has HTTP headers the shared manifest cannot represent ({headers}).",
            headers=", ".join(unsupported_headers),
        )
    safe = dict(u._adopt_entry(cli, spec))
    auth = safe.get("auth")
    auth_env = auth.get("env") if isinstance(auth, dict) else None
    if auth_env:
        safe["auth"] = {"env": auth_env}
    problem = u._validate_stub_entry(name, safe)
    if problem:
        return "", t("the live config carries an entry I refuse to import ({reason}).", reason=problem)
    return u._emit_manifest_stub(name, safe), ""


def build(u, cli: str) -> AdoptPlan:
    plan = AdoptPlan(manifest_path=u._manifest_path())
    try:
        manifest_servers = u.load_mcp_manifest(plan.manifest_path).get("servers", {})
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises  # nexgen: allow reason="returned as the plan's error"
        plan.code, plan.error = 2, t("invalid MCP manifest ({error}).", error=exc)
        return plan
    known = {name.replace("-", "_") if cli == "codex" else name for name in manifest_servers}
    skipped: list[str] = []
    live = u._load_live(cli, known, skipped)
    if live is None:
        plan.code = 3
        plan.note = t("{cli} config not present (not installed, or never launched): nothing to adopt.", cli=cli)
        return plan
    extras = {k: v for k, v in live.items() if k not in known}
    if not extras:
        plan.note = t("{cli}: every live server is already in the manifest -- nothing to adopt.", cli=cli)
    for name in sorted(extras):
        stub, refusal = _stub(u, cli, name, extras[name])
        if refusal:
            if cli != "dsh":
                plan.code, plan.error = 2, refusal
                return plan
            skipped.append(name)
            continue
        plan.names.append(name)
        plan.stubs.append(stub)
    if skipped:
        skipped_note = t(
            "Skipped DSH MCP entries that could not be read or proposed: {names}.",
            names=", ".join(sorted(set(skipped))),
        )
        plan.note = f"{plan.note} {skipped_note}".strip()
    return plan


def apply(u, plan: AdoptPlan) -> tuple[bool, str, Path | None]:
    """Writes the planned stubs: (ok, error, backup)."""
    if any("<AUTH>" in s for s in plan.stubs):
        return False, t("a server carries a literal secret (<AUTH>). Convert it to an env-var reference before adopting."), None
    return u.insert_server_stubs(plan.manifest_path, plan.stubs)
