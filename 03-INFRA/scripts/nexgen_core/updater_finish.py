# nexgen: one-job reason="finish the alignment of a release that is installed but was never aligned"
"""The release is in the tree and this machine was never aligned with it: finish the steps after the merge.

An update cut off after the merge leaves the new files in place and the machine half old: skill links that
point nowhere, assistant files not rewritten. The next `nexgen update` finds the version already installed,
so it has to ask a second question: was this machine ever aligned with it? The answer is a small file in the
state directory, written when an alignment that followed a release succeeds. Updaters before 4.0 write no
journal and no such file, so after one of them the alignment runs once more; on an aligned machine it
changes nothing.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import update_notes
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.updater_errors import UpdateError
from nexgen_core.updater_steps import StepLog

ALIGNED_FILE = "update-aligned-version"


def aligned_version(state_dir: Path) -> str:
    try:
        return (state_dir / ALIGNED_FILE).read_text(encoding="utf-8").strip()
    except OSError:  # nexgen: allow reason="no record means never aligned: one more alignment, which changes nothing if it was"
        return ""


def record_aligned(state_dir: Path, version: str) -> None:
    try:
        atomic_write_text(state_dir / ALIGNED_FILE, version + "\n")
    except OSError:  # nexgen: allow reason="remembering is a courtesy; failing to would only mean one more alignment"
        pass


def finish_alignment(run) -> int:
    """`run` is the `UpdateRun` that found nothing to install. 0 when there was nothing to finish either."""
    u, target = run.u, run.target
    if run.args.check or not target.release or target.version != run.current:
        return 0
    if aligned_version(run.state_dir) == run.current or not update_notes.carries(run.engine_repo, target.ref, u._git):
        return 0
    print("\n" + t("{target} is installed, with no record that this machine finished aligning with it: running that once now.", target=target.label))
    pin_file = run.data_repo / "99-INDEX" / "ENGINE-PIN.txt" if run.split_topology else None
    log = StepLog(run.report, total=4 if pin_file else 3, environ=run.env)
    head = u._git(run.engine_repo, "rev-parse", "HEAD").stdout.strip()
    if pin_file:
        with log.step("pin", t("Publishing the engine pin")):
            if not pin_file.is_file() or pin_file.read_text(encoding="utf-8").strip() != head:
                u._commit_split_pin(pin_file=pin_file, target_head=head, target=target.label, data_repo=run.data_repo, entry=run.entry)
    with log.step("apply", t("Aligning this machine with {target} (nexgen sync)", target=target.label)):
        if u._run([*run.entry, "apply"], cwd=run.data_repo, check=False, capture=False).returncode != 0:
            raise UpdateError("nexgen sync failed while finishing the alignment: run 'nexgen doctor', fix it, then 'nexgen update --yes'")
    with log.step("deploy", t("Rebuilding the server stacks this release moved")):
        # Git's own note of where the cut-off merge started; without it nothing is known to have moved.
        before = u._git(run.engine_repo, "rev-parse", "--verify", "-q", "ORIG_HEAD", check=False)
        u._redeploy_stacks(
            engine_repo=run.engine_repo, data_repo=run.data_repo, state_dir=run.state_dir,
            previous_head=before.stdout.strip() if before.returncode == 0 else "", target=target,
        )
    with log.step("doctor-after", t("Checking the machine after the update")):
        after = u._doctor(run.entry, data_repo=run.data_repo)
        u._readable(after, label="final")
        run.report.doctor["after"] = u._doctor_counts(after)
    record_aligned(run.state_dir, run.current)
    if after[0]:
        print(t("This machine is aligned with {target}; the doctor still reports {count} failures: run 'nexgen doctor'.",
                target=target.label, count=after[0]))
    else:
        print(t("This machine is aligned with {target}: the doctor reports no failures.", target=target.label))
    return 0
