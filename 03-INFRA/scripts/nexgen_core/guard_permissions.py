"""Installs the Vault's declared guardrail hook in every CLI that runs here.

One job: read the private permission manifest (one guardrail hook body per
CLI) and hand it to `nexgen_core.runtimes` as a plain path. The mechanism
lives there; this component only decides what to ask it for.

The policy is Vault-private data, never the public engine's: without that
manifest the phase only runs legacy cleanup, so no end user inherits someone
else's guardrail. It used to be a method of `GuardRunner`, beside the git
quarantine and the instruction pointers; the coordinator keeps a one-line
method that calls this.

A manifest may still carry a `posture:` block from an earlier engine. It is
ignored here, on purpose: the permission mode is each app's own setting now,
and `nexgen doctor` says so once. Parsing must not care what shape it has.
"""
from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

import yaml

from nexgen_core.action_notes import WARN
from nexgen_core.i18n import t
from nexgen_core.runtimes import apply_all as apply_runtimes
from nexgen_core.save_reminders import read_settings

logger = logging.getLogger(__name__)

_BASE_BODY_NAME = "nexgen-guardrail-base.mjs"
_BASE_POLICY_NAME = "nexgen-guardrail-base-policy.json"
_OVERLAY_NAME = "nexgen-guardrail-base-overlay.json"


def _resolve_inside_permissions(manifest_path: Path, value: str, label: str) -> tuple[Path | None, str | None]:
    candidate = (manifest_path.parent / value).resolve()
    try:
        is_inside = candidate.is_relative_to(manifest_path.parent.resolve())
    except (OSError, ValueError):
        is_inside = False
    if not is_inside:
        return None, WARN + t(
            "The guardrail refused {name}: it points outside permissions/. Move it inside permissions/, then run 'nexgen sync'.",
            name=label,
        )
    from nexgen_core.runtimes.base import Runtime

    if not Runtime._is_safe_hook_filename(Path(value).name):
        return None, WARN + t("runtime-permissions: {name} has an unsafe hook filename, guardrail rejected", name=label)
    if not candidate.is_file():
        return None, WARN + t("runtime-permissions: guardrail body missing ({path})", path=candidate)
    return candidate, None


def _base_body(engine_hooks_dir: Path) -> Path | None:
    candidate = engine_hooks_dir / _BASE_BODY_NAME
    return candidate if candidate.is_file() else None


def guardrail_body(vault_data: Path) -> tuple[Path | None, list[str]]:
    """The one guardrail body the private permission manifest declares, and why there is none.

    The POLICY -- which body, for which CLIs -- is Vault-private data
    (03-INFRA/agent-universal-layer/permissions/manifest.yaml), never the public engine's:
    without that file the answer is "no body", so no end user inherits someone else's
    guardrail. The refusals are returned, not printed, because the caller owns the
    wording of the phase it is running.
    """
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    if not manifest_path.is_file():
        return None, []
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return None, [WARN + t("runtime-permissions: could not read {path} ({error})", path=manifest_path, error=exc)]
    if not isinstance(raw, dict):
        return None, [WARN + t("runtime-permissions: the root of {path} is not a map", path=manifest_path)]

    # Only one guardrail policy is supported (the first declared hook):
    # it's the only real case, and generalizing to an arbitrary list of
    # events/matchers per CLI is exactly the five-map complexity this
    # package replaces.
    for spec in raw.get("hooks") or []:
        if not isinstance(spec, dict) or not isinstance(spec.get("file"), str):
            continue
        candidate, refusal = _resolve_inside_permissions(manifest_path, spec["file"], spec.get("name", spec["file"]))
        if refusal:
            return None, [refusal]
        return candidate, []
    return None, []


def _overlay_from_manifest(vault_data: Path) -> tuple[Path | None, list[str]]:
    """Private overlay data file that widens or restricts the public base policy.

    Declared in the same manifest as `policy_overlay: <file>`. When present and no
    private hook body is declared, the engine installs the public base body and deploys
    this overlay next to it so the base body can merge it.
    """
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    if not manifest_path.is_file():
        return None, []
    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None, []
    if not isinstance(raw, dict):
        return None, []
    overlay = raw.get("policy_overlay")
    if not isinstance(overlay, str) or not overlay.strip():
        return None, []
    candidate, refusal = _resolve_inside_permissions(manifest_path, overlay, "policy_overlay")
    if refusal:
        return None, [refusal]
    return candidate, []


def _staged_base_with_overlay(engine_hooks_dir: Path, overlay: Path) -> Path | None:
    """A temp staging dir containing the base body, its policy data, and the private overlay."""
    base = _base_body(engine_hooks_dir)
    if base is None:
        return None
    staging = Path(tempfile.mkdtemp(prefix="nexgen-guardrail-"))
    shutil.copy2(base, staging / base.name)
    policy = engine_hooks_dir / _BASE_POLICY_NAME
    if policy.is_file():
        shutil.copy2(policy, staging / policy.name)
    shutil.copy2(overlay, staging / _OVERLAY_NAME)
    return staging / base.name


def apply_runtime_permissions(runner) -> list[str]:
    """Guardrail hook for every installed CLI.

    The POLICY is read by :func:`guardrail_body`; the mechanism that applies it lives in
    nexgen_core.runtimes. Here we only translate what it answers into plain arguments.
    """
    engine_hooks_dir = runner.engine_root / "agent-universal-layer" / "hooks"
    body, refusals = guardrail_body(runner.vault_data)
    reminders = read_settings(runner.vault_data)
    if refusals:
        return refusals
    if body is not None:
        # Private policy body declared: keep existing behavior exactly.
        return apply_runtimes(
            home=runner.home,
            engine_hooks_dir=engine_hooks_dir,
            guardrail_source=body,
            reminders=reminders,
        )

    overlay, overlay_refusals = _overlay_from_manifest(runner.vault_data)
    if overlay_refusals:
        return overlay_refusals

    source = _staged_base_with_overlay(engine_hooks_dir, overlay) if overlay is not None else _base_body(engine_hooks_dir)
    if source is None:
        # No private policy and no public base body in this engine: only reminders/cleanup.
        return apply_runtimes(home=runner.home, engine_hooks_dir=engine_hooks_dir, reminders=reminders)

    try:
        return apply_runtimes(
            home=runner.home,
            engine_hooks_dir=engine_hooks_dir,
            guardrail_source=source,
            reminders=reminders,
        )
    finally:
        if overlay is not None:
            shutil.rmtree(source.parent, ignore_errors=True)
