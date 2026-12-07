"""What the update tells the person before it moves anything, and the policy that decides whether it may.

One job: show the plan (where, which release, what it carries), stop when there is nothing to do, apply the signature
and ceiling rules, and ask for the yes. Each function takes the `updater` module's view first and calls back through
it (a test that replaces `updater._settled` or `_gate_on_signature` still does); `updater.py` keeps the names.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from nexgen_core import update_channel, updater_steps
from nexgen_core.i18n import t
from nexgen_core.release_trust import TagVerdict
from nexgen_core.updater_errors import ConfirmationNeeded, UpdateError, UpdateRefused
from nexgen_core.updater_steps import Report


def announce(u, engine_repo: Path, data_repo: Path, current: str, target: update_channel.TargetPlan) -> None:
    print(t("Engine: {path}", path=engine_repo))
    print(t("Data:   {path}", path=data_repo))
    print(t("Current: v{version}", version=current))
    print(t("Channel: {channel}", channel=target.channel))
    if target.channel_target is not None:
        print(t("Target:  {label} (VERSION {version}; {detail})", label=target.label, version=target.version, detail=target.channel_target.detail))
    else:
        print(t("Latest released target: {ref}", ref=target.ref))


def settled(u, engine_repo: Path, current: str, target: update_channel.TargetPlan, *, requested: str | None) -> bool:
    """True when there is nothing to do, with the reason printed. Never moves the tree."""
    if not target.release:
        if target.rev == u._git(engine_repo, "rev-parse", "HEAD").stdout.strip():
            print(t("NeXgen Engine is already at {label}.", label=target.label))
            return True
        return False
    if update_channel.version_tuple(target.version) < update_channel.version_tuple(current):
        # Two different situations, and only one of them is a fault. Somebody who
        # names an older version explicitly asked for a thing that will not
        # happen, and has to be told so. Being ahead of the newest release is
        # simply what running a pre-release looks like: reporting it hourly as a
        # refusal told a person that something had gone wrong when nothing had.
        if requested:
            raise UpdateError(
                f"refusing to downgrade from v{current} to {target.ref}; use the manual recovery runbook"
            )
        print(t("v{current} is ahead of the newest release ({ref}): nothing to update to. Expected on a pre-release; the next published release will be picked up.", current=current, ref=target.ref))
        return True
    if update_channel.version_tuple(target.version) == update_channel.version_tuple(current):
        print(t("NeXgen Engine is already at the requested released version."))
        from nexgen_core.update_notes import say_if_tree_off_release

        say_if_tree_off_release(engine_repo, target.ref, u._git)
        return True
    return False


def present_notes(u, engine_repo: Path, current: str, target: update_channel.TargetPlan, report: Report) -> TagVerdict:
    """Shows what the target carries and returns the signature verdict that admits it."""
    if target.release:
        print("\n" + t("Release notes:") + "\n")
        notes = u._changelog_between(engine_repo, current, target.ref)
        report.notes = updater_steps.headlines(notes)
        print(notes)
        verdict = u._release_verdict(engine_repo, target.ref)
    else:
        print("\n" + t("Commits carried by {label}:", label=target.label) + "\n")
        print(update_channel.commits_at(engine_repo, target.rev))
        # The signature was judged when the target was chosen, against the same
        # anchor a release uses. Judging it again here could only produce a
        # second answer to a question already answered.
        verdict = target.channel_target.verdict  # type: ignore[union-attr]
    if verdict.ok:
        print("\n" + t("Release signature: verified ({detail}).", detail=verdict.detail))
    else:
        print("\n" + t("WARNING: the signature of {ref} could not be verified: {detail}.", ref=target.ref, detail=verdict.detail), file=sys.stderr)
    return verdict


def gate_on_signature(u, args: argparse.Namespace, target: update_channel.TargetPlan, verdict: TagVerdict) -> None:
    """The release policy on an unverified signature, or nothing when it is verified.

    Installing without a check happens in exactly two cases: the machine has no
    verifier program at all (BAD and UNTRUSTED already refused inside
    _release_verdict, in every mode), or the installer said so with
    --allow-unverified. An unsigned or otherwise unverifiable release without
    the flag refuses below: anyone able to publish an unsigned tag must not be
    able to install code on a whole fleet of unattended machines.
    """
    if verdict.ok:
        return
    if args.unattended and not verdict.no_verifier:
        raise UpdateError(
            f"unattended update refuses {target.ref}: its signature could not be verified "
            f"({verdict.detail}); recover by running 'nexgen update --target {target.ref.removeprefix('v')}' "
            "--allow-unverified interactively once you have checked the release"
        )
    if args.allow_unverified or verdict.no_verifier:
        print("\n" + t("Note: the signature of {ref} could not be checked on this machine; installing anyway.", ref=target.ref))
        return
    raise UpdateRefused(
        f"release {target.ref} could not be verified ({verdict.detail}). "
        "Nothing was installed. Rerun with --allow-unverified only after checking the release by hand."
    )


def stop_if_settled(
    u,
    engine_repo: Path, current: str, target: update_channel.TargetPlan, args: argparse.Namespace, state_dir: Path,
) -> bool:
    """True when there is nothing to install; remembers an explicit channel choice either way.

    A switch to a channel that is already installed is still an answer:
    `--channel stable` on a machine that follows nightly and is already at the release
    has to be remembered, or the next bare run would follow nightly again.
    """
    if not u._settled(engine_repo, current, target, requested=args.target):
        return False
    if args.channel:
        u._remember_channel(state_dir, target.channel)
    return True


def enforce_ceiling(u, args: argparse.Namespace, target: update_channel.TargetPlan, current: str, state_dir: Path) -> None:
    """The ceiling caps an unattended RELEASE jump; a nightly or beta target is a proved opt-in."""
    if args.unattended and target.release:
        u._assert_within_unattended_ceiling(current, target.ref, u._read_ceiling(state_dir))


def confirm(u, input_fn: Callable[[str], str], *, current: str, target: str) -> bool:
    try:
        answer = input_fn(f"Upgrade NeXgen Engine from v{current} to {target}? [y/N] ")
    except EOFError:
        raise ConfirmationNeeded(t(
            "A confirmation is needed and there is no keyboard to ask. "
            "Look at the plan with 'nexgen update --check', then run 'nexgen update --yes'."
        )) from None
    return answer.strip().lower() in {"y", "yes"}
