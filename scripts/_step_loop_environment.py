"""The step-loop driver's adapter to the shared-state library: the reference and the check points.

The driver watches the machine state every checkout shares (see `_shared_state.py`) at three
moments of a pipeline it drives, and this module is how it asks, so `_step_loop_record.py`,
`_step_loop_record_commit.py` and `step_loop.py` gain calls and no comparison logic:

    ensure_reference(task)         the driver's first call: take the reference when none exists
    check_return(task, ...)        an agent returned, before anything is gated or judged
    check_commit(task, ...)        the gate passed, before the commit
    open_disturbance(task)         what `next` reads: the disturbance still waiting for a person

A check answers `Clean`, `Restored` or `Disturbed(report)`. A disturbance is logged as the `disturbance` event
and its full report is written to `DISTURBANCE_<n>.md` before the answer is returned, so the stop
that follows always has something to point at. The same disturbed state found again re-reports the
open disturbance instead of opening a new number; a different one takes the next.

A first disturbance whose every change is Praxion's own is put back unattended when the pipeline
authorised it (`restore_unattended` decides, the library restores and reads the machine back): a
restore that took is logged `restored` and the check answers `Restored`, which the caller treats
as it treats `Clean` and which carries what was put back; the adapter also appends that record to
the pipeline's `LEARNINGS.md` and prints one line naming it on stderr. A restore that did not take
is logged `restore-failed` and the check answers `Disturbed`, its report saying the restore
failed. A disturbance found when one was found before restores nothing, whatever its kind, and its
report names the first and asks for a root-cause step. Anything else restores nothing. The adapter adds no judgement of its
own: the store, the lock, the reference, the decision and the restore are the library's. A store,
log or machine it cannot read raises (`StoreError`, `CommonDirUnresolvedError`); a check that
cannot tell is never reported clean. A reference a clean exit closed is no longer watched, so a
check against one is `Clean`.

3.9-safe at runtime: `X | None` appears only in annotations.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, Union

from _shared_state import (
    Change,
    CheckPoint,
    StepCommit,
    StepReturn,
    TakenBy,
    compare,
    judge,
    restore_unattended,
)
from _shared_state_capture import capture
from _shared_state_log import (
    DisturbanceFound,
    Lifecycle,
    LoggedChange,
    Open,
    Record,
    ReferenceFound,
    RestoreDidNotTake,
    RestoreMode,
    RestoreRan,
)
from _shared_state_report import (
    DisturbanceReport,
    Report,
    ReportedChange,
    describe_check_point,
    render_report,
    visible_name,
)
from _shared_state_restore import Restored as RestoreDone
from _shared_state_restore import gather_recognisers, restore
from _shared_state_store import NoReferenceError, PipelineStore, StoredReference, existing_stores
from shared_state import (
    PLUGIN_ROOT,
    chosen_gate_blocks,
    post_fingerprint,
    reference_fingerprint,
    take_pipeline_reference,
)


class EnvironmentTask(Protocol):
    """What the adapter reads of the driver's task: the pipeline's slug and the worktree that holds
    its `.ai-work/<slug>/`, which is also the checkout whose shared state is watched."""

    @property
    def slug(self) -> str: ...
    @property
    def work(self) -> Path: ...


@dataclass(frozen=True)
class Clean:
    """The shared state equals the reference."""


@dataclass(frozen=True)
class Disturbed:
    """The shared state differs: disturbance `number`, its report, and the stored full report."""

    number: int
    report: Report
    report_path: Path


NOTICE_ENTRY_CAP = 3  # entries the one-line notice names before it counts the rest


@dataclass(frozen=True)
class Restored:
    """A restore ran and the machine now equals the reference: what was put back, where it was
    found, when, and the fingerprints of the reference and of the disturbed state. The check
    that answers it has already logged, recorded and told it; the caller goes on as for `Clean`."""

    number: int
    entries: tuple[str, ...]
    check_point: str
    at: str
    reference_fp: str
    disturbed_fp: str

    @property
    def notice(self) -> str:
        """The one line that tells the user."""
        shown = ", ".join(self.entries[:NOTICE_ENTRY_CAP])
        more = len(self.entries) - NOTICE_ENTRY_CAP
        named = f"{shown} and {more} more" if more > 0 else shown
        return (
            f"shared-state: restored {named} to the pipeline's reference after disturbance "
            f"{self.number} (found at {self.check_point})"
        )

    @property
    def learnings_entry(self) -> str:
        """The entry appended to the pipeline's `LEARNINGS.md`."""
        return (
            f"- **[step-loop driver] Unattended restore of disturbance {self.number}**: put back "
            f"{', '.join(self.entries)}, found at {self.check_point}, restored at {self.at}. "
            f"Reference fingerprint {self.reference_fp}; disturbed state fingerprint "
            f"{self.disturbed_fp}. A second disturbance restores nothing and asks for a "
            "root-cause step."
        )


Verdict = Union[Clean, Restored, Disturbed]  # noqa: UP007

RESTORED_UNATTENDED = "restored-unattended"  # the envelope warning code of a restore that took


def restored_warnings(found: Verdict) -> tuple[tuple[str, str], ...]:
    """The envelope warnings a check's answer carries: the restore's notice, else none."""
    return ((RESTORED_UNATTENDED, found.notice),) if isinstance(found, Restored) else ()


@dataclass(frozen=True)
class OpenDisturbance:
    """A disturbance no one has resolved. `step` is null when it was found outside the loop."""

    number: int
    step: str | None
    report_path: Path


def ensure_reference(task: EnvironmentTask) -> str | None:
    """Take the pipeline's reference now when it holds none; the one-line notice, else `None`."""
    store = _store(task)
    if store.reference_path.exists():
        return None
    reference = take_pipeline_reference(task.work, store, TakenBy.DRIVER_FIRST_CALL)
    return (
        f"shared-state: {task.slug} held no reference, so one was taken now at the driver's "
        f"first call ({reference.taken_at}); changes made before it are not checked"
    )


def check_return(task: EnvironmentTask, step: str, request: str, agent: str) -> Verdict:
    """Compare when `agent` has returned for `request` of `step`, before its gate runs."""
    return _check(task, StepReturn(step, request, agent))


def check_commit(task: EnvironmentTask, step: str, request: str) -> Verdict:
    """Compare after the gate of `request` passed, before the driver commits it."""
    return _check(task, StepCommit(step, request))


def open_disturbance(task: EnvironmentTask) -> OpenDisturbance | None:
    """The disturbance still open in the pipeline, or `None` (no reference, a closed one, or none)."""
    store = _store(task)
    if not store.reference_path.exists():
        return None
    lifecycle = store.read_lifecycle()
    record = None if lifecycle.closed else lifecycle.open
    if record is None:
        return None
    return OpenDisturbance(
        record.number, _step_of(record.disturbance.check_point), store.report_path(record.number)
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _store(task: EnvironmentTask) -> PipelineStore:
    return PipelineStore.for_task(task.work, task.slug)


def _step_of(check_point: CheckPoint) -> str | None:
    return check_point.step if isinstance(check_point, (StepReturn, StepCommit)) else None


def _check(task: EnvironmentTask, check_point: CheckPoint) -> Verdict:
    store = _store(task)
    if not store.reference_path.exists():  # the lock lives in the store a reference creates
        raise NoReferenceError(f"{task.slug} holds no reference")
    with store.locked():
        stored = store.read_reference()
        lifecycle = store.read_lifecycle()
        if lifecycle.closed:
            return Clean()
        reference = stored.reference
        current = capture(reference.snapshot.locations, existing_stores(reference))
        changes = compare(reference, current)
        if not changes:
            _close_open(store, lifecycle)
            return Clean()
        reported = _judged(task.work, stored, changes)
        lifecycle, record = _logged(store, lifecycle, reported, check_point)
        if _may_restore_unattended(lifecycle, record, reported, check_point):
            at = _utc_now()
            lifecycle = _restored(store, stored, record, reported, at)
            record = lifecycle.records[record.number - 1]
            if not record.is_open:
                return _told(store, stored, record, reported, at)
        return _disturbed(store, stored, lifecycle, record, reported)


def _close_open(store: PipelineStore, lifecycle: Lifecycle) -> None:
    """A comparison that finds the state equal to the reference ends any open disturbance."""
    record = lifecycle.open
    if record is not None:
        store.append_event(ReferenceFound(record.number))


def _judged(
    root: Path, stored: StoredReference, changes: tuple[Change, ...]
) -> tuple[ReportedChange, ...]:
    recognisers = gather_recognisers(
        stored.reference.snapshot.locations,
        changes,
        blocks=chosen_gate_blocks(root, PLUGIN_ROOT),
        plugin_root=PLUGIN_ROOT,
    )
    return tuple(ReportedChange(change, judge(change, recognisers)) for change in changes)


def _logged(
    store: PipelineStore,
    lifecycle: Lifecycle,
    reported: tuple[ReportedChange, ...],
    check_point: CheckPoint,
) -> tuple[Lifecycle, Record]:
    """Log the disturbance unless it re-reports the open one (the same state found again)."""
    fingerprint = post_fingerprint(item.change for item in reported)
    numbering = lifecycle.numbering(fingerprint)
    if not numbering.re_report:
        logged = tuple(
            LoggedChange(item.change.entry, item.change.kind, item.eligibility) for item in reported
        )
        lifecycle = store.append_event(
            DisturbanceFound(numbering.n, check_point, logged, fingerprint)
        )
    return lifecycle, lifecycle.records[numbering.n - 1]


def _may_restore_unattended(
    lifecycle: Lifecycle,
    record: Record,
    reported: tuple[ReportedChange, ...],
    check_point: CheckPoint,
) -> bool:
    """A restore runs unattended at most once per disturbance: one already tried and failed waits
    for a person, whatever the decision would say now."""
    return isinstance(record.status, Open) and restore_unattended(
        lifecycle.authorised,
        record.number - 1,
        (item.eligibility for item in reported),
        check_point,
    )


def _restored(
    store: PipelineStore,
    stored: StoredReference,
    record: Record,
    reported: tuple[ReportedChange, ...],
    at: str,
) -> Lifecycle:
    """Put the disturbance back from the reference and log what became of it. The library reads
    the machine again after writing and answers `Restored` only when it equals the reference."""
    outcome = restore(store, reported)
    if isinstance(outcome, RestoreDone):
        return store.append_event(
            RestoreRan(
                record.number,
                RestoreMode.UNATTENDED,
                reference_fingerprint(stored.reference),
                record.disturbance.post_fingerprint,
                at,
            )
        )
    return store.append_event(
        RestoreDidNotTake(record.number, f"the unattended restore failed: {outcome.reason}")
    )


def _told(
    store: PipelineStore,
    stored: StoredReference,
    record: Record,
    reported: tuple[ReportedChange, ...],
    at: str,
) -> Restored:
    """Record a restore that took in the pipeline's learnings and tell the user in one line."""
    restored = Restored(
        record.number,
        tuple(visible_name(item.change.entry) for item in reported),
        describe_check_point(record.disturbance.check_point),
        at,
        reference_fingerprint(stored.reference),
        record.disturbance.post_fingerprint,
    )
    store.append_learnings(restored.learnings_entry)
    print(restored.notice, file=sys.stderr)
    return restored


def _disturbed(
    store: PipelineStore,
    stored: StoredReference,
    lifecycle: Lifecycle,
    record: Record,
    reported: tuple[ReportedChange, ...],
) -> Disturbed:
    report = render_report(
        DisturbanceReport(
            slug=store.slug,
            n=record.number,
            check_point=record.disturbance.check_point,
            changes=reported,
            reference_taken_at=stored.reference.taken_at,
            handling=record.status,
            authorised=lifecycle.authorised,
            earlier=lifecycle.records[: record.number - 1],
            store_dir=store.root,
        )
    )
    return Disturbed(record.number, report, store.write_report(record.number, report.full))
