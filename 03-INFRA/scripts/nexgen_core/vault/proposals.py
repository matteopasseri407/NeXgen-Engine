"""The preview a person saw, kept so that a later yes runs exactly that text.

nexgen: one-job reason="keep each grooming proposal with the Vault commit it was computed on, and hand it back only while that still holds"
One job: save the tranche a preview showed into this machine's state, and give it
back to `apply` only for the same Vault at the same clean commit, text unchanged.

From a chat the yes arrives in a later run than the preview. Proposing again
there would execute something the person never read, so the saved text is the
only thing a later `apply --yes` may run. Anything doubtful is refused, and the
way out is always a new preview.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.errors import NexgenError
from nexgen_core.files import write_private_text
from nexgen_core.git_ops import run_git
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.vault import gate

_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{12}")


class ProposalError(NexgenError, RuntimeError):
    """No saved preview can be applied; the message says why and to preview again."""


@dataclass(frozen=True)
class Proposal:
    """One saved preview: its id, the text shown, the commit it was computed on and the log of that pass."""

    id: str
    tranche: str
    head: str
    log: Path


def state_dir() -> Path:
    """Where grooming keeps its clones, records and saved previews (`GROOM_STATE_DIR` overrides)."""
    return Path(os.environ.get("GROOM_STATE_DIR") or resolve_home() / ".local" / "state" / "vault-groom")


def clean_head(vault: Path) -> str | None:
    """The Vault's commit when nothing is uncommitted, else None: only then does a commit name what was read."""
    if not gate.working_tree_is_clean(vault):
        return None
    done = run_git(vault, "rev-parse", "HEAD")
    return done.stdout.strip() if done.returncode == 0 else None


def latest_id(state: Path) -> str | None:
    """The id of the preview shown last, or None when the last one saved nothing."""
    pointer = state / "proposals" / "latest"
    return pointer.read_text(encoding="utf-8").strip() if pointer.is_file() else None


def forget_latest(state: Path) -> None:
    """A new preview starts: an older one must stop being "the last one", even if the new one fails."""
    (state / "proposals" / "latest").unlink(missing_ok=True)


def save(state: Path, *, vault: Path, head: str, tranche: str, log: Path, timestamp: str) -> str:
    """Keep this preview and make it the last one; returns its id."""
    digest = gate.hash_bytes(tranche.encode("utf-8"))
    proposal_id = f"{timestamp}-{digest[:12]}"
    folder = state / "proposals"
    folder.mkdir(parents=True, exist_ok=True)
    record = {"vault": str(vault.resolve()), "head": head, "sha256": digest, "tranche": tranche, "log": str(log)}
    write_private_text(folder / f"{proposal_id}.json", json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    write_private_text(folder / "latest", proposal_id + "\n")
    return proposal_id


def _refuse(reason: str) -> ProposalError:
    """Every refusal ends with the same way out."""
    return ProposalError(t("nexgen vault groom: {reason} Nothing was done: run 'nexgen vault groom' for a new preview.",
                           reason=reason))


def _read(state: Path, proposal_id: str, refuse=_refuse) -> tuple[dict, Proposal]:
    """The record of one id and the proposal in it, refused when it is missing or its text changed."""
    path = state / "proposals" / f"{proposal_id}.json"
    if not _ID.fullmatch(proposal_id) or not path.is_file():
        raise refuse(t("there is no saved preview '{id}'.", id=proposal_id))
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        found = Proposal(proposal_id, str(record["tranche"]), str(record["head"]), Path(str(record["log"])))
        digest = gate.hash_bytes(found.tranche.encode("utf-8"))
        intact = digest == record["sha256"] and proposal_id.endswith(digest[:12])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise refuse(t("the saved preview '{id}' cannot be read.", id=proposal_id)) from exc
    if not intact:
        raise refuse(t("the text of the saved preview '{id}' was changed after it was shown.", id=proposal_id))
    return record, found


def load(state: Path, vault: Path, wanted: str | None = None) -> Proposal:
    """The preview `wanted` (else the last one), only while this Vault is clean and at the commit it was read on."""
    proposal_id = wanted or latest_id(state)
    if not proposal_id:
        raise _refuse(t("there is no saved preview to apply."))
    found = load_for_vault(state, vault, proposal_id)
    if clean_head(vault) != found.head:
        raise _refuse(t("the Vault changed since that preview."))
    return found


def load_for_vault(state: Path, vault: Path, proposal_id: str, refuse=_refuse) -> Proposal:
    """Verify ownership and content before callers check whole-Vault or per-note freshness."""
    record, found = _read(state, proposal_id, refuse)
    if record.get("vault") != str(vault.resolve()):
        raise refuse(t("the saved preview belongs to another Vault."))
    return found
